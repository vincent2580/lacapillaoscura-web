#!/usr/bin/env python3
"""La Capilla Oscura v2 · last check before a freshly built site replaces the published one.

  python site_guard.py <new site dir> [<published site dir>] [--accept-shrink]

Exit 0 = OK to publish · 5 = refuse (the published site stays as it is). Standard library only.
Refuses when: a required page/file is missing or empty, CNAME is not lacapillaoscura.es, agenda.json has no events or
non-public fields, a private field / placeholder / private phrase shows up anywhere in the site, the Templos KML does
not parse or does not match the Templos page, or (vs the published site) the agenda shrank under 25 % (>= 8 events
before) or the Templos list under 50 % (--accept-shrink overrides after a real clean-up).
Noticias (contract §15.3.7): every <img> of every page is a local file of the site; nothing points at sacristia.*;
no e-mail address other than info@; /noticias/ and its item pages are all present and linked both ways; every news
photo is a JPEG <= 5 MB without EXIF/XMP/IPTC, named <id>-<16 hex>.jpg, and is used by a page.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

DOMAIN = "lacapillaoscura.es"
REQUIRED = ("index.html", "agenda/index.html", "lo-que-suena/index.html", "cronicas/index.html", "saber/index.html",
            "templos/index.html", "tienda/index.html", "sobre/index.html", "aviso-legal/index.html",
            "privacidad/index.html", "404.html", "aviso-legal.html", "agenda.json", "agenda.ics", "CNAME",
            "robots.txt", "assets/site.css", "assets/lco.js", "assets/agenda.js", "assets/templos.js",
            "citacion/index.html", "mis-misas/index.html", "assets/papel.css", "assets/lienzo.js", "assets/citacion.js",
            "assets/mis-misas.js", "assets/inicio.js",
            "templos/LCO-Templos-Madrid.kml", "templos/LCO-Templos-Madrid.kmz", "templos/LCO-Templos-Madrid.csv")
PUBLIC_FIELDS = {"id", "date", "date_end", "time", "title", "venue", "type", "genre", "price", "url", "pick"}
LEAKS = ('"verify"', '"hidden"', "place_id", "src:e-", "{{", "{%", "[tu texto", "visited", "geo_q", "heard_on",
         "Nada encontrado para", "Aliada natural de LCO", "guías antiguas", "nota interna", "NIF", "Culto a la música",
         "CULTO A LA MÚSICA", "@gmail", "/Volumes/", "/Users/", "entrada comprada",
         "Mis entradas", "pendiente de conectar")
GIG_DEBERES = re.compile(r"deberes:\s*[^()<]{2,60}\(\d{1,2} [a-z]{3}")  # 'deberes: <gig> (9 mar …' = a concert he attends
KML_NS = "{http://www.opengis.net/kml/2.2}"
EMAIL = "info@lacapillaoscura.es"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE = re.compile(r'\b(src|srcset)="([^"]*)"')
NEWS_PHOTO_RE = re.compile(r"^n-\d{8}-\d{4}-\d{2}-[0-9a-f]{16}\.jpg$")
PHOTO_MAX = 5 * 1024 * 1024


def leak_hit(text):
    """The first guard-refused string in a piece of feed text (or None): the builder leaves such a noticia / texto out
    instead of letting the whole site be refused."""
    for k in LEAKS:
        if k in text:
            return k
    if GIG_DEBERES.search(text):
        return "deberes linked to a concert"
    return None


def jpeg_problem(b):
    if len(b) > PHOTO_MAX:
        return "larger than 5 MB"
    if b[:3] != b"\xff\xd8\xff":
        return "not a JPEG"
    i = 2
    while i + 4 <= len(b):
        if b[i] != 0xFF:
            return "broken JPEG segments"
        mk = b[i + 1]
        if mk == 0xFF:
            i += 1
            continue
        if mk in (0xD9, 0xDA):
            break
        if 0xD0 <= mk <= 0xD7 or mk == 0x01:
            i += 2
            continue
        if mk in (0xE1, 0xED):
            return "has EXIF/XMP/IPTC metadata"
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return None


def check_noticias(new):
    """§15.3.7 checks for every page + the news section (only present when the feed has noticias)."""
    errs = []
    for p in sorted(new.rglob("*.html")):
        txt = p.read_text(encoding="utf-8")
        rel = p.relative_to(new)
        for tag in IMG_RE.findall(txt):
            for _, val in ATTR_RE.findall(tag):
                for u in [x.strip().split(" ")[0] for x in val.split(",") if x.strip()]:
                    if not u.startswith("/") or u.startswith("//"):
                        errs.append(f"{rel}: <img> not local: {u[:80]}")
                    elif not (new / u.lstrip("/").split("?")[0]).is_file():
                        errs.append(f"{rel}: <img> file missing: {u[:80]}")
        if "sacristia." in txt:
            errs.append(f"{rel} points at sacristia.*")
        mails = {m for m in EMAIL_RE.findall(txt) if m.lower() != EMAIL}
        if mails:
            errs.append(f"{rel} contains an e-mail address other than {EMAIL}")
    nd = new / "noticias"
    photos = sorted((new / "assets" / "noticias").glob("*")) if (new / "assets" / "noticias").is_dir() else []
    if nd.exists():
        if not (nd / "index.html").is_file():
            errs.append("noticias/ has no index.html")
        else:
            idx = (nd / "index.html").read_text(encoding="utf-8")
            items = sorted(d.name for d in nd.iterdir() if d.is_dir())
            if not items:
                errs.append("noticias/index.html without any noticia page")
            for s in items:
                if not (nd / s / "index.html").is_file():
                    errs.append(f"noticias/{s}/ has no index.html")
                if f'href="/noticias/{s}/"' not in idx:
                    errs.append(f"noticias/{s}/ is not listed on /noticias/")
            for s in set(re.findall(r'href="/noticias/([a-z0-9-]+)/"', idx)) - set(items):
                errs.append(f"/noticias/ links a missing page noticias/{s}/")
        if not (new / "assets" / "feed.css").is_file():
            errs.append("noticias/ present but assets/feed.css missing")
    elif "/noticias/" in (new / "index.html").read_text(encoding="utf-8"):
        errs.append("index.html links /noticias/ but the section is missing")
    used = set()
    for p in new.rglob("*.html"):
        used.update(re.findall(r"/assets/noticias/([^\"' ,?]+)", p.read_text(encoding="utf-8")))
    for f in photos:
        if not NEWS_PHOTO_RE.match(f.name):
            errs.append(f"assets/noticias/{f.name}: unexpected file")
            continue
        why = jpeg_problem(f.read_bytes())
        if why:
            errs.append(f"assets/noticias/{f.name}: {why}")
        if f.name not in used:
            errs.append(f"assets/noticias/{f.name} is not used by any page")
    return errs


def events_of(p):
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("events")
    except (OSError, ValueError, AttributeError):
        return None


def n_templos(site):
    try:
        return len(re.findall(r'<li class="card tp" id="p-', (site / "templos/index.html").read_text(encoding="utf-8")))
    except OSError:
        return None


def check(new, cur=None, accept_shrink=False):
    errs = []
    for f in REQUIRED:
        p = new / f
        if not p.is_file() or p.stat().st_size == 0:
            errs.append(f"missing or empty: {f}")
    if errs:
        return errs
    if not (new / ".nojekyll").is_file():
        errs.append("missing .nojekyll")
    if (new / "CNAME").read_text(encoding="utf-8").strip() != DOMAIN:
        errs.append(f"CNAME is not {DOMAIN}")
    evs = events_of(new / "agenda.json")
    if not isinstance(evs, list) or not evs:
        errs.append("agenda.json has no events (never publish an empty agenda)")
    else:
        extra = set().union(*(e.keys() for e in evs if isinstance(e, dict))) - PUBLIC_FIELDS
        if extra:
            errs.append(f"agenda.json has non-public fields {sorted(extra)}")
    for p in sorted(new.rglob("*")):
        if p.suffix not in (".html", ".json", ".kml", ".csv", ".ics") or not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8")
        hits = [k for k in LEAKS if k in txt]
        if p.name == "agenda.ics":  # event titles are the organisers' words, never Vincent's: only the field checks
            hits = [k for k in hits if k in ("place_id", "src:e-", "{{", "/Volumes/", "/Users/")]
        if GIG_DEBERES.search(txt):
            hits.append("deberes linked to a concert")
        if hits:
            errs.append(f"{p.relative_to(new)} contains {hits}")
    if "Colto a la música" not in (new / "index.html").read_text(encoding="utf-8"):
        errs.append("index.html lost the slogan 'Colto a la música'")
    try:
        root = ET.parse(new / "templos/LCO-Templos-Madrid.kml").getroot()
        marks = root.findall(f".//{KML_NS}Placemark")
        with zipfile.ZipFile(new / "templos/LCO-Templos-Madrid.kmz") as z:
            same = z.read("doc.kml") == (new / "templos/LCO-Templos-Madrid.kml").read_bytes()
        if not same:
            errs.append("KMZ doc.kml differs from the KML")
        if len(marks) != n_templos(new):
            errs.append(f"KML has {len(marks)} placemarks but the Templos page {n_templos(new)} templos")
    except (ET.ParseError, zipfile.BadZipFile, KeyError, OSError) as err:
        errs.append(f"Templos KML/KMZ unusable: {err}")
    errs += check_noticias(new)
    if cur and not accept_shrink:
        old = events_of(cur / "agenda.json")
        if isinstance(evs, list) and isinstance(old, list) and len(old) >= 8 and len(evs) < 0.25 * len(old):
            errs.append(f"agenda shrank from {len(old)} to {len(evs)} events (< 25 %)")
        ot, nt = n_templos(cur), n_templos(new)
        if ot and nt is not None and ot >= 8 and nt < 0.5 * ot:
            errs.append(f"Templos shrank from {ot} to {nt} (< 50 %)")
    return errs


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) not in (1, 2):
        print(__doc__, file=sys.stderr)
        return 2
    cur = Path(args[1]) if len(args) == 2 else None
    errs = check(Path(args[0]), cur, "--accept-shrink" in argv)
    for e in errs:
        print(f"site_guard: {e}", file=sys.stderr)
    if errs:
        print("site_guard: REFUSED -> the published site stays as it is", file=sys.stderr)
        return 5
    print(f"site_guard: OK ({len(events_of(Path(args[0]) / 'agenda.json'))} events, {n_templos(Path(args[0]))} templos)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
