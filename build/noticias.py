"""La Capilla Oscura v2 · Noticias + Textos de la web from La Sacristía's public site feed (contract §15.3.5 / §15.3.7).

Both feed keys are OPTIONAL (a feed without them builds exactly as before) and CLOSED: an unknown key in a noticia, its
photo, link or event, or a texto id outside content/textos.json refuses the feed (SourceError -> build exit 3), the
same rule as CR-P23-WEB-1. A single malformed noticia is skipped with a warning (as templos/escucha are).

Text (noticia body, page texts) uses La Sacristía's mini-format, rendered here exactly like the SPA's Bitácora
renderer (app/web/js/bitacora.js renderBody/inline): blank line = paragraph, lines starting "- " = bullets,
**x** = bold, bare https:// URLs = links. Everything is HTML-escaped; the feed can never inject markup.

News photos are downloaded at build time from La Sacristía's /public/news-photo/<id>?h=<16 hex> (302 to S3), paced
(the /public throttle is 1 request/s), checked (JPEG, <= 5 MB, no EXIF/XMP/IPTC segment, sha256 starts with h) and
stored as assets/noticias/<id>-<h>.jpg. A file of that name already published (--photo-cache) is reused without a
download. Visitors never load anything from sacristia.*. A photo that cannot be fetched or fails a check is left out
(the noticia is published without it, with a warning) and retried on the next build.
Standard library only (+ Pillow, lazily, for the picture size).
"""
import datetime as dt
import hashlib
import io
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from markupsafe import Markup, escape

NOTICIA_KEYS = {"id", "slug", "title", "date", "body", "photo", "link", "event"}
PHOTO_KEYS = {"url", "w", "h", "alt"}
LINK_KEYS = {"label", "url"}
EVENT_KEYS = {"date", "title", "venue"}
MAX_NOTICIAS = 50
PHOTO_MAX_BYTES = 5 * 1024 * 1024
PHOTO_DIR = "assets/noticias"
ALLOWED_EMAIL = "info@lacapillaoscura.es"
ID_RE = re.compile(r"^n-\d{8}-\d{4}-\d{2}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class SourceError(Exception):
    """The feed breaks the closed shape: refuse it (build exit 3, nothing written)."""


def warn(msg):
    print(f"  ! {msg}", file=sys.stderr)


# ---------------------------------------------------------------- mini-format (port of bitacora.js)
TOKEN = re.compile(r"\*\*([^*\n]+?)\*\*|https://[^\s<>\"'`]+")


def _trim_url(u):
    """A URL ending in ")." or "." loses that tail (it stays plain text); a balanced ")" is kept."""
    url = u
    while re.search(r"[.,;:!?)\]]$", url):
        if url.endswith(")") and url.count("(") >= url.count(")"):
            break
        url = url[:-1]
    return url


def _link(url):
    return (f'<a class="rt-a" href="{escape(url)}" rel="noopener noreferrer external" target="_blank">{escape(url)}'
            '<span class="sr"> (abre en otra pestaña)</span></a>')


def inline_html(text, in_bold=False):
    s, out, last, pos = str(text), [], 0, 0
    while True:
        m = TOKEN.search(s, pos)
        if not m:
            break
        if m.group(1) is not None and in_bold:  # no nested bold: the markers stay plain text
            pos = m.end()
            continue
        if m.start() > last:
            out.append(str(escape(s[last:m.start()])))
        if m.group(1) is not None:
            out.append("<strong>" + inline_html(m.group(1), True) + "</strong>")
            last = pos = m.end()
        else:
            url = _trim_url(m.group(0))
            out.append(_link(url) if len(url) > len("https://") else str(escape(url)))
            last = pos = m.start() + len(url)
    out.append(str(escape(s[last:])))
    return "".join(out)


def blocks(text):
    """mini-format -> [("p", [line, …]) | ("ul", [item, …])] exactly as bitacora.js renderBody groups them."""
    out = []
    for b in re.split(r"\n[ \t]*\n+", str(text or "").replace("\r\n", "\n").replace("\r", "\n")):
        if not b.strip():
            continue
        cur = None
        for line in b.split("\n"):
            m = re.match(r"^\s*- (.*)$", line)
            kind, val = ("ul", m.group(1)) if m else ("p", line)
            if cur is None or cur[0] != kind:
                cur = (kind, [])
                out.append(cur)
            cur[1].append(val)
    return out


def rich(text, cls=None, wrap_cls=None):
    """mini-format -> safe HTML (Markup). One plain paragraph = one <p class=cls> (the markup the site used for page
    texts before the feed existed); several blocks or a list = <div class="rt …"> around <p>/<ul class="rt-ul">."""
    bl = blocks(text)
    if not bl:
        return Markup("")
    attr = f' class="{escape(cls)}"' if cls is not None else ""
    if len(bl) == 1 and bl[0][0] == "p":
        return Markup(f"<p{attr}>" + "<br>".join(inline_html(x) for x in bl[0][1]) + "</p>")
    parts = []
    for kind, items in bl:
        if kind == "p":
            parts.append("<p>" + "<br>".join(inline_html(x) for x in items) + "</p>")
        else:
            parts.append('<ul class="rt-ul">' + "".join(f"<li>{inline_html(x)}</li>" for x in items) + "</ul>")
    div_cls = " ".join(c for c in ("rt", wrap_cls if wrap_cls is not None else cls) if c)
    return Markup(f'<div class="{div_cls}">' + "".join(parts) + "</div>")


def plain(text, n):
    """One-line excerpt (markers dropped, still text only), like the SPA's list preview."""
    t = re.sub(r"\s+", " ", re.sub(r"^\s*- ", "· ", str(text or "").replace("**", ""), flags=re.M)).strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------- feed parsing (closed shapes)
def _str(v, name, lo, hi, one_line=False):
    if not isinstance(v, str):
        raise ValueError(f"{name} is not text")
    if not lo <= len(v.strip() if lo else v) <= hi:
        raise ValueError(f"{name} length {len(v)} outside {lo}–{hi}")
    if CTRL_RE.search(v) or (one_line and "\n" in v):
        raise ValueError(f"{name} has control characters / line breaks")
    return v


def _https(v, name, hi):
    _str(v, name, 1, hi, one_line=True)
    u = urllib.parse.urlsplit(v)
    if u.scheme != "https" or not u.hostname or re.search(r"[\s\"'<>`]", v):
        raise ValueError(f"{name} is not an https URL")
    return v


def foreign_emails(*texts):
    return sorted({e for t in texts if t for e in EMAIL_RE.findall(t) if e.lower() != ALLOWED_EMAIL})


def parse_noticias(raw, origin, photo_origin, leak_check=None):
    """Feed `noticias` (list, optional) -> clean list (newest first as the feed sends them, max 50).
    photo_origin = scheme://host[:port] the photo URLs must use (the feed's own origin)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise SourceError(f"{origin}: noticias is not a list")
    out, slugs, ids = [], set(), set()
    p_re = re.compile(r"^" + re.escape(photo_origin.rstrip("/")) + r"/public/news-photo/(?P<id>n-\d{8}-\d{4}-\d{2})"
                      r"\?h=(?P<h>[0-9a-f]{16})$")
    for n, x in enumerate(raw):
        if isinstance(x, dict):
            if set(x) - NOTICIA_KEYS:
                raise SourceError(f"{origin}: noticia #{n} has non-public keys {sorted(set(x) - NOTICIA_KEYS)}")
            for k, keys in (("photo", PHOTO_KEYS), ("link", LINK_KEYS), ("event", EVENT_KEYS)):
                if isinstance(x.get(k), dict) and set(x[k]) - keys:
                    raise SourceError(f"{origin}: noticia #{n} {k} has non-public keys {sorted(set(x[k]) - keys)}")
        try:
            if not isinstance(x, dict) or not isinstance(x.get("id"), str) or not ID_RE.match(x["id"]):
                raise ValueError("bad id")
            if x["id"] in ids:
                raise ValueError(f"duplicate id {x['id']}")
            if not isinstance(x.get("slug"), str) or not SLUG_RE.match(x["slug"]) or len(x["slug"]) > 60:
                raise ValueError(f"bad slug {x.get('slug')!r}")
            if x["slug"] in slugs:
                raise ValueError(f"duplicate slug {x['slug']}")
            title = _str(x.get("title"), "title", 1, 120, one_line=True).strip()
            day = dt.date.fromisoformat(x["date"]) if isinstance(x.get("date"), str) else None
            if day is None:
                raise ValueError("no date")
            body = _str(x.get("body", ""), "body", 0, 4000) if x.get("body") is not None else ""
            if CTRL_RE.search(body.replace("\t", " ")):
                raise ValueError("body has control characters")
            photo = None
            if x.get("photo") is not None:
                p = x["photo"]
                if not isinstance(p, dict) or not isinstance(p.get("url"), str):
                    raise ValueError("photo is not {url,w,h,alt}")
                m = p_re.match(p["url"])
                if not m or m.group("id") != x["id"]:
                    raise ValueError(f"photo url {p['url']!r} is not {photo_origin}/public/news-photo/<this id>?h=<16 hex>")
                for k in ("w", "h"):
                    if not isinstance(p.get(k), int) or isinstance(p.get(k), bool) or not 1 <= p[k] <= 10000:
                        raise ValueError(f"photo {k} is not a size")
                alt = _str(p.get("alt") or "", "photo alt", 0, 140, one_line=True).strip()
                photo = {"url": p["url"], "w": p["w"], "h": p["h"], "alt": alt, "hash": m.group("h")}
            link = None
            if x.get("link") is not None:
                lk = x["link"]
                if not isinstance(lk, dict):
                    raise ValueError("link is not {label,url}")
                url = _https(lk.get("url"), "link url", 400)
                label = _str(lk.get("label") or "", "link label", 0, 60, one_line=True).strip()
                link = {"url": url, "label": label or (urllib.parse.urlsplit(url).hostname or url)}
            event = None
            if x.get("event") is not None:
                ev = x["event"]
                if not isinstance(ev, dict):
                    raise ValueError("event is not {date,title,venue}")
                event = {"date": dt.date.fromisoformat(ev.get("date") or ""),
                         "title": _str(ev.get("title"), "event title", 1, 200, one_line=True).strip(),
                         "venue": _str(ev.get("venue") or "", "event venue", 0, 200, one_line=True).strip()}
            mails = foreign_emails(title, body, link and link["label"], link and link["url"])
            if mails:
                raise ValueError(f"e-mail address other than {ALLOWED_EMAIL} ({len(mails)})")
            if leak_check:
                hit = leak_check(" ".join(filter(None, [title, body, photo and photo["alt"], link and link["label"],
                                                        link and link["url"], event and event["title"],
                                                        event and event["venue"]])))
                if hit:
                    raise ValueError(f"text the site guard refuses: {hit}")
        except (ValueError, TypeError, KeyError) as err:
            warn(f"{origin}: noticia #{n} skipped: {err}")
            continue
        ids.add(x["id"])
        slugs.add(x["slug"])
        out.append({"id": x["id"], "slug": x["slug"], "title": title, "date": day, "body": body, "photo": photo,
                    "link": link, "event": event})
        if len(out) == MAX_NOTICIAS:
            break
    return out


def parse_textos(raw, origin, known_ids, leak_check=None):
    """Feed `textos` (object, optional) -> {block id: text}. Unknown id -> refuse the feed; a non-text / too long /
    guard-refused value is ignored (that block keeps the text of content/textos.json) with a warning."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise SourceError(f"{origin}: textos is not an object")
    extra = set(raw) - set(known_ids)
    if extra:
        raise SourceError(f"{origin}: textos has unknown block ids {sorted(extra)}")
    out = {}
    for k in sorted(raw):
        v = raw[k]
        try:
            _str(v, f"texto {k}", 0, 2000)
            if CTRL_RE.search(v.replace("\t", " ")):
                raise ValueError("control characters")
            mails = foreign_emails(v)
            if mails:
                raise ValueError(f"e-mail address other than {ALLOWED_EMAIL}")
            hit = leak_check(v) if leak_check else None
            if hit:
                raise ValueError(f"text the site guard refuses: {hit}")
        except ValueError as err:
            warn(f"{origin}: texto {k} ignored: {err}")
            continue
        if v.strip():
            out[k] = v
    return out


# ---------------------------------------------------------------- photos
def jpeg_problem(b, want_hash=None):
    """None if b is a JPEG we may publish, else the reason."""
    if len(b) > PHOTO_MAX_BYTES:
        return f"larger than {PHOTO_MAX_BYTES} bytes"
    if b[:3] != b"\xff\xd8\xff":
        return "not a JPEG"
    i = 2
    while i + 4 <= len(b):  # walk the marker segments up to the image data
        if b[i] != 0xFF:
            return "broken JPEG segments"
        marker = b[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0xD9, 0xDA):  # EOI / SOS: no more metadata segments
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            i += 2
            continue
        seg_len = int.from_bytes(b[i + 2:i + 4], "big")
        if marker in (0xE1, 0xED):  # APP1 (EXIF / XMP), APP13 (IPTC / Photoshop)
            return "has EXIF/XMP/IPTC metadata"
        i += 2 + seg_len
    if want_hash and hashlib.sha256(b).hexdigest()[:16] != want_hash:
        return "sha256 does not match h"
    return None


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _url_ok(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect to a non-https URL refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _url_ok(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" or (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))


_OPENER = urllib.request.build_opener(_HttpsOnlyRedirect)


def download(url, timeout=30, tries=2, wait=2.5):
    if not _url_ok(url):
        raise OSError(f"refusing non-https photo URL {url!r}")
    req = urllib.request.Request(url, headers={"Accept": "image/jpeg", "User-Agent": "lco-public-rebuild/1"})
    last = None
    for attempt in range(1, tries + 1):
        try:
            with _OPENER.open(req, timeout=timeout) as r:
                body = r.read(PHOTO_MAX_BYTES + 1)
            return body
        except urllib.error.HTTPError as err:
            last = f"HTTP {err.code}"
            if err.code < 500 and err.code != 429:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            last = f"{type(err).__name__}: {err}"
        if attempt < tries:
            time.sleep(wait)
    raise OSError(f"cannot fetch the photo: {last}")


class PhotoFetcher:
    """Gets each noticia photo into memory (reused from cache_dir when present, else downloaded, paced) BEFORE the
    output folder is touched; write(out) then stores them as <out>/assets/noticias/<id>-<h>.jpg."""

    def __init__(self, cache_dir=None, pace=1.2, offline=False):
        self.cache = Path(cache_dir) if cache_dir else None
        self.pace, self.offline = pace, offline
        self.last = time.monotonic()  # the feeds were just fetched from the same /public throttle
        self.stats = {"reused": 0, "downloaded": 0, "failed": 0}
        self.files = {}

    def _get(self, url):
        gap = self.pace - (time.monotonic() - self.last)
        if gap > 0:
            time.sleep(gap)
        try:
            return download(url)
        finally:
            self.last = time.monotonic()

    def fetch(self, nid, photo):
        """-> {"src", "w", "h", "alt"} for the page, or None (published without a photo; warning printed)."""
        name = f"{nid}-{photo['hash']}.jpg"
        data, how = None, None
        if self.cache and (self.cache / name).is_file():
            b = (self.cache / name).read_bytes()
            why = jpeg_problem(b, photo["hash"])
            if why is None:
                data, how = b, "reused"
            else:
                warn(f"cached photo {name} is unusable ({why}): downloading again")
        if data is None:
            if self.offline:
                warn(f"noticia {nid}: photo not in the cache and downloads are off: published without it")
                self.stats["failed"] += 1
                return None
            try:
                b = self._get(photo["url"])
            except OSError as err:
                warn(f"noticia {nid}: {err}: published without its photo (the next build retries)")
                self.stats["failed"] += 1
                return None
            why = jpeg_problem(b, photo["hash"])
            if why:
                warn(f"noticia {nid}: photo refused ({why}): published without it")
                self.stats["failed"] += 1
                return None
            data, how = b, "downloaded"
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                if im.format != "JPEG":
                    raise ValueError("not a JPEG")
                w, h = im.size
        except Exception as err:  # noqa: BLE001
            warn(f"noticia {nid}: photo unreadable ({err}): published without it")
            self.stats["failed"] += 1
            return None
        self.files[name] = data
        self.stats[how] += 1
        return {"src": f"/{PHOTO_DIR}/{name}", "w": w, "h": h, "alt": photo["alt"]}

    def write(self, out):
        if not self.files:
            return
        d = Path(out) / PHOTO_DIR
        d.mkdir(parents=True, exist_ok=True)
        for name, data in sorted(self.files.items()):
            (d / name).write_bytes(data)
