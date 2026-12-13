#!/usr/bin/env python3
"""Add Instagram posts to the site's "Lo último" (build/content/instagram.json + build/static/ig/).

Each post is published on the site AUTOMATICALLY at its date and time (Europe/Madrid): the site is rebuilt every
20 min and build.py shows only posts whose time has come. Pictures are re-encoded here (JPEG, no EXIF) at 1080 and
540 px wide, so build.py only copies files.

    python build/ig_add.py POSTS.json          # POSTS.json = [{id, date, time, title, text, href, href_label,
                                               #                images: [abs paths of the JPG/PNG slides, in order]}]
    python build/ig_add.py POSTS.json --replace   # replace posts that already have the same id

id: lowercase letters, digits and '-' (e.g. "2026-12-18-templos"). Only feed posts (never stories with sticker
placeholders). Uses Pillow (already in build/requirements.txt).
"""
import argparse
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
CONTENT = HERE / "content" / "instagram.json"
IMG_DIR = HERE / "static" / "ig"  # NOT under img/: build.py copies only the pictures of posts already due
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,60}$")
WIDTHS = (1080, 540)
KEYS = {"id", "date", "time", "title", "text", "href", "href_label", "images"}


def jpeg(path, width):
    im = Image.open(path)
    im = im.convert("RGB")
    if im.width != width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82, optimize=True, progressive=True)  # no exif= → no EXIF written
    return buf.getvalue(), im.size


def check(p):
    bad = set(p) - KEYS
    if bad:
        sys.exit(f"ig_add: {p.get('id')}: unknown keys {sorted(bad)}")
    if not ID_RE.match(p.get("id") or ""):
        sys.exit(f"ig_add: bad id {p.get('id')!r}")
    dt.date.fromisoformat(p["date"])
    if not re.fullmatch(r"\d{2}:\d{2}", p.get("time") or ""):
        sys.exit(f"ig_add: {p['id']}: time must be HH:MM")
    for k in ("title", "text"):
        if not (p.get(k) or "").strip():
            sys.exit(f"ig_add: {p['id']}: {k} is required")
    if p.get("href") and not re.match(r"^(/|https://)", p["href"]):
        sys.exit(f"ig_add: {p['id']}: href must start with / or https://")
    if not p.get("images"):
        sys.exit(f"ig_add: {p['id']}: at least one image")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("posts")
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()
    new = json.loads(Path(a.posts).read_text(encoding="utf-8"))
    cur = json.loads(CONTENT.read_text(encoding="utf-8")) if CONTENT.exists() else {"posts": []}
    have = {p["id"]: p for p in cur["posts"]}
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    for p in new:
        check(p)
        if p["id"] in have and not a.replace:
            sys.exit(f"ig_add: {p['id']} already exists (use --replace)")
        imgs = []
        for n, src in enumerate(p["images"], 1):
            name = f"{p['id']}-{n}"
            for w in WIDTHS:
                data, size = jpeg(src, w)
                (IMG_DIR / f"{name}-{w}.jpg").write_bytes(data)
                if w == WIDTHS[0]:
                    full = size
            imgs.append({"name": name, "w": full[0], "h": full[1]})
        have[p["id"]] = {"id": p["id"], "date": p["date"], "time": p["time"], "title": p["title"].strip(),
                         "text": p["text"].strip(), "href": p.get("href") or "", "href_label": p.get("href_label") or "",
                         "images": imgs}
        print(f"  + {p['id']} ({len(imgs)} images)")
    posts = sorted(have.values(), key=lambda x: (x["date"], x["time"], x["id"]))
    CONTENT.write_text(json.dumps({"_comment": "Lo último: Instagram feed posts, each shown from its date/time "
                                   "(Europe/Madrid). Written by build/ig_add.py.", "posts": posts},
                                  ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
