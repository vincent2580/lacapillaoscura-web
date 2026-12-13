#!/usr/bin/env python3
"""La Hoja Parroquial · helper for whoever writes the articles (the Sunday routine or a person). Guide: build/HOJA.md.

    python build/hoja_add.py check                 # every article in build/content/hoja/: valid? when does it go live?
    python build/hoja_add.py check --data          # + templo ids / crónica slugs against the published site (repo root)
    python build/hoja_add.py cover NAME PHOTO [--top 0.4]
        # a cover that is not one of the site's walls: build/static/hoja/NAME-1080.jpg and NAME-720.jpg (16:9 crop at
        # --top, 0 = top … 1 = bottom; JPEG without EXIF/GPS). Then use "cover": {"img": "hoja/NAME", "alt": "…"}.
        # Only photos Vincent took or published himself (never AI images, never faces of the public).

Standard library + Pillow (already in build/requirements.txt). Nothing here publishes: the site's rebuild does, at the
article's own date and time (Europe/Madrid).
"""
import argparse
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hoja as hj  # noqa: E402
import site_guard as sg  # noqa: E402

REPO = HERE.parent


def cmd_check(a):
    ok, n = True, 0
    templo_ids, slugs = set(), set()
    if a.data:
        page = (REPO / "templos" / "index.html").read_text(encoding="utf-8")
        templo_ids = set(re.findall(r'<li class="card tp" id="([^"]+)"', page))
        slugs = {c["slug"] for c in json.loads((HERE / "content" / "cronicas.json").read_text(encoding="utf-8"))["cronicas"]}
    try:
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo(hj.MADRID))
    except Exception:  # noqa: BLE001
        now = dt.datetime.now()
    key = (now.date().isoformat(), now.strftime("%H:%M"))
    for f in sorted(Path(a.dir).glob("*.json")):
        n += 1
        try:
            art = json.loads(f.read_text(encoding="utf-8"))
            hj.check_article(art, f.stem)
            hit = next((h for h in map(sg.leak_hit, hj.strings_of(art)) if h), None)
            if hit:
                raise hj.Bad(f"refused text: {hit}")
            for b in art["blocks"]:
                for pid in (b.get("ids") or []) + ([b["templo"]] if b.get("templo") else []):
                    if templo_ids and pid not in templo_ids:
                        print(f"  ? {f.name}: templo {pid} is not on the published Templos page")
                if b.get("t") == "cronica" and slugs and b.get("slug") not in slugs:
                    print(f"  ? {f.name}: crónica {b.get('slug')} does not exist")
            state = "oculto" if art.get("hidden") else ("publicado" if (art["date"], art["time"]) <= key else "programado")
            print(f"  ✓ {art['date']} {art['time']}  {state:10}  /hoja/{art['id']}/  ({art['kind']}) {art['title']}")
        except (hj.Bad, ValueError) as err:
            ok = False
            print(f"  ✗ {f.name}: {err}")
    print(f"{n} article(s) in {a.dir}" + ("" if ok else " · some are NOT valid (they stay off the site)"))
    return 0 if ok else 1


def cmd_cover(a):
    from PIL import Image
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", a.name):
        sys.exit("cover: NAME = lowercase letters, digits and single '-'")
    with Image.open(a.photo) as src:
        im = src.convert("RGB")
    w, h = im.size
    th = round(w * 9 / 16)
    if th <= h:
        top = round((h - th) * min(1, max(0, a.top)))
        im = im.crop((0, top, w, top + th))
    else:
        tw = round(h * 16 / 9)
        left = (w - tw) // 2
        im = im.crop((left, 0, left + tw, h))
    hj.COVERS.mkdir(parents=True, exist_ok=True)
    for width in (1080, 720):
        out = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS) if im.width != width else im
        buf = io.BytesIO()
        out.save(buf, "JPEG", quality=84, optimize=True, progressive=True)  # no exif= -> no EXIF/GPS
        (hj.COVERS / f"{a.name}-{width}.jpg").write_bytes(buf.getvalue())
        print(f"  + build/static/hoja/{a.name}-{width}.jpg {out.size[0]}x{out.size[1]} ({len(buf.getvalue()) // 1024} KB)")
    print(f'use: "cover": {{"img": "hoja/{a.name}", "alt": "…"}}')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--dir", default=str(hj.CONTENT))
    c.add_argument("--data", action="store_true")
    v = sub.add_parser("cover")
    v.add_argument("name")
    v.add_argument("photo")
    v.add_argument("--top", type=float, default=0.4)
    a = ap.parse_args()
    sys.exit(cmd_check(a) if a.cmd == "check" else cmd_cover(a))


if __name__ == "__main__":
    main()
