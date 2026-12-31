"""La Hoja Parroquial: the weekly web articles of lacapillaoscura.es (build/content/hoja/<id>.json, guide: build/HOJA.md).

- One JSON file per article. It goes live by itself at its `date` + `time` (Europe/Madrid) with the next rebuild
  (every 20 min). Before that nothing of it (page, pictures, share card) is written to the site.
- Its blocks are drawn with the site's own data where it exists (Templos, agenda, Lo que suena, crónicas), so
  addresses, upcoming concerts and links stay current. The text is the article's own (Vincent's words / his posts).
- A broken article or block is left out with a warning on stderr: it never stops the rebuild of the rest of the site.
- Share card (og:image, 1200x630 JPEG, no metadata) drawn here with Pillow and the site's own fonts: deterministic,
  so an unchanged article never changes a byte of the site.
"""
import datetime as dt
import json
import re
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTENT = HERE / "content" / "hoja"
COVERS = HERE / "static" / "hoja"          # covers that are not one of the site's walls (copied only once due)
FONTS = HERE / "static" / "fonts"
MADRID = "Europe/Madrid"

KINDS = {  # kind -> (stamp, section the article belongs to, label of that section)
    "semana": ("Horario de misas", "/agenda/", "el Horario de misas"),
    "glosario": ("Saber", "/saber/", "Saber"),
    "novedades": ("Lo que suena", "/lo-que-suena/", "Lo que suena"),
    "previa": ("Previa", "/agenda/", "el Horario de misas"),
    "guia": ("Guía de templos", "/templos/", "Templos"),
    "aviso": ("Aviso", "/tienda/", "la Tienda"),
    "pregunta": ("Pregunta", "/cronicas/", "Crónicas"),
    "nota": ("Desde la capilla", "/hoja/", "La Hoja"),
}
# the walls of build/static/img that can be a cover (1080 + 720 px wide), with their size
WALLS = {"wall-crowd": (1080, 590), "wall-resurrection": (1080, 590), "wall-rig": (1080, 370),
         "wall-riviera": (1080, 590)}
GLOSARIO = [  # same words as /saber/ (glosario de la capilla)
    ("misa", "Misa", "Concierto"), ("vigilia", "Vigilia", "Fiesta o noche de club"),
    ("procesion", "Procesión", "Festival"), ("reliquias", "Reliquias", "Feria de discos o tienda"),
    ("arte-sacro", "Arte sacro", "Museo, exposición o cine"),
]
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
COVER_RE = re.compile(r"^(?:wall-[a-z]+|hoja/[a-z0-9]+(?:-[a-z0-9]+)*)$")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TOKENS = ("@avisame", "@instagram", "@mymaps", "@kml", "@ics", "@email")
TOP_KEYS = {"id", "date", "time", "kind", "title", "dek", "cover", "blocks", "instagram", "hidden"}
BLOCKS = {  # block type -> allowed keys (besides "t")
    "texto": {"text"}, "titulo": {"text"}, "cita": {"text", "who"},
    "templos": {"ids", "notes"}, "semana": {"from", "to", "title", "max", "empty"},
    "discos": {"release_date", "items"}, "glosario": {"examples"},
    "concierto": {"title", "date", "templo", "event", "note"},
    "pregunta": {"text", "help", "subject"}, "cronica": {"slug", "text"}, "mapa": {"text"},
    "botones": {"items"}, "edicion": {"text"},
}
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MONTHS_LONG = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
               "noviembre", "diciembre"]
DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
DAYS_SHORT = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


class Bad(ValueError):
    pass


def warn(msg):
    print(f"  ! hoja: {msg}", file=sys.stderr)


# ---------------------------------------------------------------- validation (closed shapes)
def _text(v, name, lo, hi, one_line=True):
    if not isinstance(v, str):
        raise Bad(f"{name} is not text")
    v = v.strip()
    if not lo <= len(v) <= hi:
        raise Bad(f"{name}: {len(v)} characters (allowed {lo}–{hi})")
    if CTRL_RE.search(v) or (one_line and "\n" in v):
        raise Bad(f"{name} has control characters" + (" or line breaks" if one_line else ""))
    return v


def _date(v, name):
    if not isinstance(v, str) or not DATE_RE.match(v):
        raise Bad(f"{name} is not YYYY-MM-DD")
    try:
        return dt.date.fromisoformat(v)
    except ValueError:
        raise Bad(f"{name} is not a real date") from None


def _href(v, name):
    v = _text(v, name, 1, 400)
    if v in TOKENS or (v.startswith("/") and not v.startswith("//")) or v.startswith("https://"):
        if re.search(r"[\s\"'<>`]", v):
            raise Bad(f"{name} has spaces or quotes")
        return v
    raise Bad(f"{name} must start with / or https:// or be one of {', '.join(TOKENS)}")


def check_block(b, n):
    if not isinstance(b, dict) or b.get("t") not in BLOCKS:
        raise Bad(f"block {n}: unknown type {b.get('t') if isinstance(b, dict) else b!r}")
    t = b["t"]
    extra = set(b) - BLOCKS[t] - {"t"}
    if extra:
        raise Bad(f"block {n} ({t}): unknown keys {sorted(extra)}")
    if t == "texto":
        _text(b.get("text"), f"block {n} text", 1, 4000, one_line=False)
    elif t == "titulo":
        _text(b.get("text"), f"block {n} text", 1, 90)
    elif t == "cita":
        _text(b.get("text"), f"block {n} text", 1, 400, one_line=False)
        if "who" in b:
            _text(b["who"], f"block {n} who", 1, 60)
    elif t == "templos":
        ids = b.get("ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 12 or not all(isinstance(x, str) for x in ids):
            raise Bad(f"block {n} ids: 1–12 templo ids")
        notes = b.get("notes") or {}
        if not isinstance(notes, dict):
            raise Bad(f"block {n} notes is not an object")
        for k, v in notes.items():
            _text(v, f"block {n} note {k}", 1, 300)
    elif t == "semana":
        a, z = _date(b.get("from"), f"block {n} from"), _date(b.get("to"), f"block {n} to")
        if z < a or (z - a).days > 31:
            raise Bad(f"block {n}: from/to must be a range of at most a month")
        if "title" in b:
            _text(b["title"], f"block {n} title", 1, 60)
        if "empty" in b:
            _text(b["empty"], f"block {n} empty", 1, 200)
        if "max" in b and (not isinstance(b["max"], int) or not 1 <= b["max"] <= 40):
            raise Bad(f"block {n} max: 1–40")
    elif t == "discos":
        if "release_date" in b:
            _date(b["release_date"], f"block {n} release_date")
        items = b.get("items") or []
        if not isinstance(items, list) or len(items) > 30:
            raise Bad(f"block {n} items: a list (max 30)")
        for i, x in enumerate(items):
            if not isinstance(x, dict) or set(x) - {"artist", "album", "year"}:
                raise Bad(f"block {n} item {i}: artist, album (year)")
            _text(x.get("artist"), f"block {n} item {i} artist", 1, 80)
            _text(x.get("album"), f"block {n} item {i} album", 1, 120)
        if not items and "release_date" not in b:
            raise Bad(f"block {n}: release_date or items")
    elif t == "glosario":
        if "examples" in b and not isinstance(b["examples"], bool):
            raise Bad(f"block {n} examples: true/false")
    elif t == "concierto":
        _text(b.get("title"), f"block {n} title", 1, 90)
        _date(b.get("date"), f"block {n} date")
        for k in ("templo", "event"):
            if k in b:
                _text(b[k], f"block {n} {k}", 1, 80)
        if "note" in b:
            _text(b["note"], f"block {n} note", 1, 300)
    elif t == "pregunta":
        _text(b.get("text"), f"block {n} text", 1, 160)
        for k in ("help", "subject"):
            if k in b:
                _text(b[k], f"block {n} {k}", 1, 200 if k == "help" else 80)
    elif t == "cronica":
        _text(b.get("slug"), f"block {n} slug", 1, 100)
        if "text" in b:
            _text(b["text"], f"block {n} text", 1, 300)
    elif t in ("mapa", "edicion"):
        if "text" in b:
            _text(b["text"], f"block {n} text", 1, 300)
    elif t == "botones":
        items = b.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 4:
            raise Bad(f"block {n} items: 1–4 buttons")
        for i, x in enumerate(items):
            if not isinstance(x, dict) or set(x) - {"label", "href"}:
                raise Bad(f"block {n} button {i}: label, href")
            _text(x.get("label"), f"block {n} button {i} label", 1, 40)
            _href(x.get("href"), f"block {n} button {i} href")


def check_article(a, file_id=None):
    """Raises Bad when the article cannot be published at all. Returns the list of usable blocks (a bad block is
    dropped with a warning, the rest of the article stays)."""
    if not isinstance(a, dict):
        raise Bad("not a JSON object")
    extra = set(a) - TOP_KEYS
    if extra:
        raise Bad(f"unknown keys {sorted(extra)}")
    aid = a.get("id")
    if not isinstance(aid, str) or not 3 <= len(aid) <= 70 or not ID_RE.match(aid):
        raise Bad(f"id {aid!r}: lowercase letters, digits and single '-' (3–70)")
    if file_id is not None and file_id != aid:
        raise Bad(f"file name {file_id}.json does not match id {aid}")
    _date(a.get("date"), "date")
    if not isinstance(a.get("time"), str) or not TIME_RE.match(a["time"]):
        raise Bad("time is not HH:MM")
    if a.get("kind") not in KINDS:
        raise Bad(f"kind must be one of {', '.join(KINDS)}")
    _text(a.get("title"), "title", 3, 90)
    _text(a.get("dek"), "dek", 0, 240)
    cv = a.get("cover")
    if cv is not None:
        if not isinstance(cv, dict) or set(cv) - {"img", "alt", "credit", "word"}:
            raise Bad("cover: {img, alt, credit} or {word}")
        if "img" in cv:
            if not isinstance(cv["img"], str) or not COVER_RE.match(cv["img"]):
                raise Bad("cover img: wall-<name> or hoja/<name>")
            if cv["img"].startswith("wall-") and cv["img"] not in WALLS:
                raise Bad(f"cover img: unknown wall {cv['img']} ({', '.join(WALLS)})")
            if cv["img"].startswith("hoja/") and not all((COVERS / f"{cv['img'][5:]}-{w}.jpg").is_file()
                                                          for w in (1080, 720)):
                raise Bad(f"cover img {cv['img']}: build/static/{cv['img']}-1080.jpg / -720.jpg missing "
                          "(make them with build/hoja_add.py cover)")
            _text(cv.get("alt"), "cover alt", 3, 200)
            if "credit" in cv:
                _text(cv["credit"], "cover credit", 1, 120)
        elif "word" in cv:
            _text(cv["word"], "cover word", 1, 24)
        else:
            raise Bad("cover needs img (+ alt) or word")
    for k in ("instagram", "hidden"):
        if k in a and not isinstance(a[k], bool):
            raise Bad(f"{k}: true/false")
    blocks = a.get("blocks")
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= 40:
        raise Bad("blocks: 1–40 blocks")
    ok = []
    for n, b in enumerate(blocks, 1):
        try:
            check_block(b, n)
            ok.append(b)
        except Bad as err:
            warn(f"{aid}: {err} (block left out)")
    if not ok:
        raise Bad("no usable block")
    return ok


def strings_of(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings_of(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings_of(v)


# ---------------------------------------------------------------- loading + due
def due_key(today, exact_day):
    """(date, HH:MM) of 'now' in Madrid. With --today (tests, previews) every article dated <= that day is due."""
    if exact_day:
        return (today.isoformat(), "99:99")
    from zoneinfo import ZoneInfo
    n = dt.datetime.now(ZoneInfo(MADRID))
    return (n.date().isoformat(), n.strftime("%H:%M"))


def load(content_dir, today, exact_day, leak_hit):
    """-> (due articles newest first, [(id, date, time) of articles not yet due])."""
    d = Path(content_dir)
    if not d.is_dir():
        return [], []
    key = due_key(today, exact_day)
    due, later = [], []
    for f in sorted(d.glob("*.json")):
        try:
            a = json.loads(f.read_text(encoding="utf-8"))
            blocks = check_article(a, f.stem)
        except (Bad, ValueError, UnicodeDecodeError) as err:
            warn(f"{f.name}: {err} (article left out)")
            continue
        if a.get("hidden"):
            continue
        hit = next((h for h in map(leak_hit, strings_of(a)) if h), None)
        if hit:
            warn(f"{f.name}: refused text ({hit}) (article left out)")
            continue
        if (a["date"], a["time"]) > key:
            later.append((a["id"], a["date"], a["time"]))
            continue
        due.append({**a, "blocks": blocks})
    due.sort(key=lambda a: (a["date"], a["time"], a["id"]), reverse=True)
    return due, later


# ---------------------------------------------------------------- labels
def date_long(d):
    return f"{DAYS[d.weekday()]} {d.day} de {MONTHS_LONG[d.month - 1]} de {d.year}"


def date_short(d):
    return f"{DAYS_SHORT[d.weekday()]} {d.day} {MONTHS[d.month - 1]}"


def week_label(a, b):
    return f"{a.day}–{b.day} {MONTHS[b.month - 1]}" if a.month == b.month else \
        f"{a.day} {MONTHS[a.month - 1]}–{b.day} {MONTHS[b.month - 1]}"


def iso_madrid(day, hhmm):
    from zoneinfo import ZoneInfo
    h, m = map(int, hhmm.split(":"))
    return dt.datetime(day.year, day.month, day.day, h, m, tzinfo=ZoneInfo(MADRID)).isoformat()


def reading_minutes(a):
    words = sum(len(s.split()) for s in strings_of({k: a.get(k) for k in ("title", "dek", "blocks")}))
    words += 40 * sum(len(b.get("ids", [])) for b in a["blocks"] if b["t"] == "templos")
    return max(1, round(words / 200))


# ---------------------------------------------------------------- blocks with the site's data
class Ctx:
    """What the blocks need from build.py (data + small helpers, so this module never imports build.py)."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


def resolve_href(h, c):
    return {"@avisame": c.avisame_href, "@instagram": c.instagram, "@mymaps": c.mymaps_url or c.exports["kml"],
            "@kml": c.exports["kml"], "@ics": "/agenda.ics", "@email": f"mailto:{c.email}"}.get(h, h)


def block_semana(b, c, a):
    start, end = dt.date.fromisoformat(b["from"]), dt.date.fromisoformat(b["to"])
    evs = sorted((e for e in c.events if c.pb.overlaps(e, start, end)), key=c.pb.sort_key)
    allweek, days = [], {}
    for e in evs:
        r = c.row(e, start, end)
        if c.pb.long_run(e, start, end):
            allweek.append(r)
        else:
            day = max(dt.date.fromisoformat(e["date"]), start)
            days.setdefault(day, []).append(r)
    out_days = [{"date": d.isoformat(), "wd": DAYS_SHORT[d.weekday()].upper(), "n": d.day,
                 "label": f"{DAYS[d.weekday()]} {d.day}", "rows": rows, "past": d < c.today}
                for d, rows in sorted(days.items())]
    if b.get("max"):
        left, cut = b["max"], []
        for d in out_days:
            if left <= 0:
                break
            cut.append({**d, "rows": d["rows"][:left]})
            left -= len(cut[-1]["rows"])
        out_days = cut
    return {"title": b.get("title") or "", "days": out_days, "allweek": allweek,
            "count": sum(len(d["rows"]) for d in out_days) + len(allweek),
            "empty": b.get("empty") or "Sin misas en el radar para estos días. Si sabes de alguna, escríbeme.",
            "range": week_label(start, end), "hid": f"h-sem-{start.isoformat()}"}


def block_discos(b, c, a):
    rd = b.get("release_date")
    live = [x for x in c.escucha if rd and x.get("group") == "novedad" and x.get("release_date") == rd]
    src = live or (b.get("items") or [])
    items = [{"artist": x["artist"], "album": x["album"], "year": x.get("year"),
              "links": c.search_links(x["artist"], x["album"])} for x in src]
    label = ""
    if rd:
        d = dt.date.fromisoformat(rd)
        label = f"{'Salieron' if d <= c.today else 'Salen'} el {DAYS[d.weekday()]} {d.day} de {MONTHS_LONG[d.month - 1]}"
    return {"items": items, "label": label} if items else None


def block_glosario(b, c, a):
    terms = []
    for tid, word, meaning in GLOSARIO:
        ex = None
        if b.get("examples", True):
            nxt = [e for e in c.events if e.get("type") == tid and c.pb.end_of(e) >= c.today]
            if nxt:
                e = min(nxt, key=c.pb.sort_key)
                ex = {"title": e["title"], "venue": e.get("venue") or "", "when": c.when_text(e),
                      "href": f"/agenda/#e-{e['id']}"}
        terms.append({"id": tid, "word": word, "meaning": meaning, "ex": ex})
    return {"terms": terms, "pick_href": "/agenda/"}


def block_templos(b, c, a):
    out = []
    for i, pid in enumerate(b["ids"], 1):
        p = c.templos_by_id.get(pid)
        if not p:
            warn(f"{a['id']}: templo {pid} is not on the Templos page (left out)")
            continue
        out.append({**p, "n": f"{len(out) + 1:02d}", "note": (b.get("notes") or {}).get(pid, "")})
    return {"places": out} if out else None


def block_concierto(b, c, a):
    d = dt.date.fromisoformat(b["date"])
    p = c.templos_by_id.get(b.get("templo") or "")
    if b.get("templo") and not p:
        warn(f"{a['id']}: templo {b['templo']} is not on the Templos page")
    ev = next((e for e in c.events if e["id"] == b.get("event")), None) if b.get("event") else None
    if b.get("event") and not ev:
        warn(f"{a['id']}: event {b['event']} is not in the public agenda (shown without tickets/calendar)")
    days = (d - c.today).days
    count = ("Hoy" if days == 0 else "Mañana" if days == 1 else f"Faltan {days} días" if days > 1
             else f"Fue el {d.day} {MONTHS[d.month - 1]}")
    row = c.row(ev, d, d) if ev else None
    return {"title": b["title"], "d": d.day, "mon": MONTHS[d.month - 1], "year": d.year,
            "wd": DAYS[d.weekday()], "date_long": date_long(d), "count": count, "future": days >= 0,
            "place": p, "venue": (p or {}).get("name") or (ev or {}).get("venue") or "", "row": row,
            "note": b.get("note") or ""}


def block_pregunta(b, c, a):
    subj = b.get("subject") or b["text"].strip("¿?")
    return {"text": b["text"], "help": b.get("help") or "",
            "mailto": f"mailto:{c.email}?subject=" + urllib.parse.quote(subj, safe="")}


def block_cronica(b, c, a):
    cr = next((x for x in c.cronicas if x["slug"] == b["slug"]), None)
    if not cr:
        warn(f"{a['id']}: crónica {b['slug']} not found (left out)")
        return None
    return {"c": cr, "text": b.get("text") or ""}


def block_botones(b, c, a):
    return {"items": [{"label": x["label"], "href": resolve_href(x["href"], c),
                       "ext": resolve_href(x["href"], c).startswith(("https://", "mailto:")),
                       "dl": x["href"] in ("@kml", "@ics")} for x in b["items"]]}


RESOLVERS = {"semana": block_semana, "discos": block_discos, "glosario": block_glosario, "templos": block_templos,
             "concierto": block_concierto, "pregunta": block_pregunta, "cronica": block_cronica,
             "botones": block_botones}


def resolve(a, c):
    out, shown = [], set()  # shown: plans already listed by an earlier "semana" block of this article
    for b in a["blocks"]:
        f = RESOLVERS.get(b["t"])
        data = f(b, c, a) if f else dict(b)
        if data is None:
            continue
        if b["t"] == "semana":
            data["allweek"] = [r for r in data["allweek"] if r["id"] not in shown]
            data["count"] = sum(len(d["rows"]) for d in data["days"]) + len(data["allweek"])
            data["hint"] = not any(x["t"] == "semana" for x in out)  # the how-to line once per article
            shown |= {r["id"] for d in data["days"] for r in d["rows"]} | {r["id"] for r in data["allweek"]}
        if b["t"] == "texto":
            data = {"html": c.rich(b["text"])}
        elif b["t"] == "titulo":
            data = {"text": b["text"], "id": "h-" + slug(b["text"])}
        elif b["t"] in ("mapa", "edicion"):
            data = {"text": b.get("text") or ""}
        out.append({"t": b["t"], **data})
    return out


def slug(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "s"


# ---------------------------------------------------------------- articles for the templates
def cover_of(a):
    cv = a.get("cover") or {}
    img = cv.get("img")
    if img and img.startswith("wall-"):
        w, h = WALLS[img]
        return {"src": f"/assets/img/{img}-1080.jpg", "small": f"/assets/img/{img}-720.jpg", "w": w, "h": h,
                "alt": cv["alt"], "credit": cv.get("credit") or "", "file": HERE / "static" / "img" / f"{img}-1080.jpg"}
    if img:
        name = img[5:]
        from PIL import Image
        with Image.open(COVERS / f"{name}-1080.jpg") as im:
            w, h = im.size
        return {"src": f"/assets/hoja/{name}-1080.jpg", "small": f"/assets/hoja/{name}-720.jpg", "w": w, "h": h,
                "alt": cv["alt"], "credit": cv.get("credit") or "", "file": COVERS / f"{name}-1080.jpg",
                "copy": [COVERS / f"{name}-{x}.jpg" for x in (1080, 720)]}
    return {"word": cv.get("word") or KINDS[a["kind"]][0]}


def build(due, c):
    """Decorates the due articles for the templates; returns (articles, issues)."""
    arts = []
    for a in due:
        d = dt.date.fromisoformat(a["date"])
        stamp, sec_href, sec_label = KINDS[a["kind"]]
        url = f"/hoja/{a['id']}/"
        x = {**a, "url": url, "d": d, "stamp": stamp, "sec_href": sec_href, "sec_label": sec_label,
             "date_short": date_short(d), "date_long": date_long(d), "iso": iso_madrid(d, a["time"]),
             "minutes": reading_minutes(a), "cover": cover_of(a), "og": f"/assets/hoja/{a['id']}-og.jpg",
             "monday": d - dt.timedelta(days=d.weekday()),
             "wa": "https://wa.me/?text=" + urllib.parse.quote(f"{a['title']}\n{c.site}{url}", safe="")}
        x["body"] = resolve(a, c)
        arts.append(x)
    weeks = sorted({x["monday"] for x in arts})
    number = {m: i + 1 for i, m in enumerate(weeks)}
    issues = []
    for m in sorted(weeks, reverse=True):
        items = [x for x in arts if x["monday"] == m]
        issues.append({"monday": m, "label": week_label(m, m + dt.timedelta(days=6)), "n": f"Nº {number[m]:03d}",
                       "items": items})
    for x in arts:
        x["issue"] = f"Hoja Nº {number[x['monday']]:03d}"
        others = [y for y in arts if y["id"] != x["id"]]
        others.sort(key=lambda y: (y["monday"] != x["monday"], -y["d"].toordinal(), y["id"]))
        x["related"] = others[:3]
    return arts, issues


# ---------------------------------------------------------------- feed + sitemap
def atom(arts, site):
    from xml.sax.saxutils import escape as esc
    upd = max(x["iso"] for x in arts)
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="es">',
           "<title>La Hoja Parroquial · La Capilla Oscura</title>",
           "<subtitle>Lo nuevo de La Capilla Oscura cada semana: guías, discos, previas y preguntas del Madrid rock y "
           "metal.</subtitle>",
           f'<link rel="alternate" type="text/html" href="{site}/hoja/"/>',
           f'<link rel="self" type="application/atom+xml" href="{site}/hoja/feed.xml"/>',
           f"<id>{site}/hoja/</id>", f"<updated>{upd}</updated>",
           "<author><name>La Capilla Oscura</name></author>"]
    for x in arts:
        out += ["<entry>", f"<title>{esc(x['title'])}</title>",
                f'<link rel="alternate" type="text/html" href="{site}{x["url"]}"/>',
                f"<id>{site}{x['url']}</id>", f"<published>{x['iso']}</published>", f"<updated>{x['iso']}</updated>",
                f'<category term="{esc(x["stamp"])}"/>', f"<summary>{esc(x['dek'] or x['title'])}</summary>",
                "</entry>"]
    out.append("</feed>")
    return "\n".join(out) + "\n"


def sitemap(paths, site, lastmod):
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p in paths:
        lm = lastmod.get(p)
        out.append(f"<url><loc>{site}{p}</loc>" + (f"<lastmod>{lm}</lastmod>" if lm else "") + "</url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- share card (og:image) with Pillow
BONE, BLACK, RED, ASH = (237, 230, 214), (23, 22, 21), (196, 22, 28), (163, 156, 144)


def _font(name, size):
    from PIL import ImageFont  # BASIC layout: same pixels with or without libraqm (Mac venv, Actions runner)
    return ImageFont.truetype(str(FONTS / name), size, layout_engine=ImageFont.Layout.BASIC)


def _spaced(draw, xy, text, font, fill, spacing):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + spacing
    return x


def _spaced_len(draw, text, font, spacing):
    return sum(draw.textlength(ch, font=font) for ch in text) + spacing * max(0, len(text) - 1)


def _wrap(draw, text, font, width):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def og_card(a, out_path):
    """1200x630 share card: cover photo (or the dark red-glow ground) + stamp + title + site name."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = 1200, 630
    cv = a["cover"]
    if cv.get("file"):
        with Image.open(cv["file"]) as src:
            im = src.convert("RGB")
        s = max(W / im.width, H / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        left, top = (im.width - W) // 2, int((im.height - H) * 0.4)
        im = im.crop((left, top, left + W, top + H))
        # darker towards the bottom and the left (where the text goes): a small gradient, scaled up
        sw, sh = 120, 63
        small = Image.new("L", (sw, sh))
        small.putdata([int(255 * 0.86 * min(1, 0.22 + 0.78 * (y / (sh - 1)) ** 1.4 + 0.5 * max(0, 1 - x / (sw * 0.75))))
                       for y in range(sh) for x in range(sw)])
        im = Image.composite(Image.new("RGB", (W, H), BLACK), im, small.resize((W, H), Image.BILINEAR))
    else:
        im = Image.new("RGB", (W, H), BLACK)
        glow = Image.new("RGB", (W, H), BLACK)
        ImageDraw.Draw(glow).ellipse((620, -360, 1500, 380), fill=(142, 16, 20))
        im = glow.filter(ImageFilter.GaussianBlur(120))
        word = cv.get("word") or a["stamp"]
        big = _font("lco-gotica.woff2", 300)
        layer = Image.new("L", (W, H))
        ImageDraw.Draw(layer).text((W - 40, -40), word, font=big, fill=36, anchor="ra")
        im = Image.composite(Image.new("RGB", (W, H), BONE), im, layer)
    d = ImageDraw.Draw(im)
    # stamp
    sf = _font("barlow-condensed-800.woff2", 30)
    label = a["stamp"].upper()
    tw = _spaced_len(d, label, sf, 4)
    st = Image.new("RGBA", (int(tw) + 40, 54), RED + (255,))
    _spaced(ImageDraw.Draw(st), (20, 9), label, sf, BONE, 4)
    st = st.rotate(1.5, resample=Image.BICUBIC, expand=True)
    im.paste(st, (64, 58), st)
    # title (LCO Gotica, 3 lines max)
    for size in (104, 96, 88, 80, 72, 64, 58):
        tf = _font("lco-gotica.woff2", size)
        lines = _wrap(d, a["title"], tf, W - 140)
        if len(lines) <= 3:
            break
    lh = int(size * 0.98)
    y = H - 118 - lh * len(lines)
    for ln in lines:
        d.text((64, y), ln, font=tf, fill=BONE)
        y += lh
    # foot: red rule + name + address
    d.rectangle((64, H - 70, 104, H - 66), fill=RED)
    nf = _font("lco-gotica.woff2", 38)
    d.text((118, H - 92), "La Capilla Oscura", font=nf, fill=BONE)
    af = _font("barlow-condensed-700.woff2", 26)
    x = 118 + d.textlength("La Capilla Oscura", font=nf) + 18
    _spaced(d, (x, H - 82), "LACAPILLAOSCURA.ES/HOJA", af, ASH, 3)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, "JPEG", quality=86, optimize=True, progressive=True)
