"""Share tags (og:*): every section page has a picture and a description; the week picture is only used in its own week."""
import html
import re
import shutil
import sys

import pytest
from conftest import FIX, REPO, TODAY, base_site, run_build

SECTIONS = ("templos", "saber", "sobre", "cronicas", "lo-que-suena", "tienda")
HERO = "assets/img/wall-riviera-1080.jpg"


def metas(page):
    t = page.read_text(encoding="utf-8")
    return {k: html.unescape(v) for k, v in re.findall(r'<meta (?:property|name)="([^"]+)" content="([^"]*)">', t)}


def test_section_pages_have_share_picture_and_description(tmp_path):
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    for s in SECTIONS:
        m = metas(out / s / "index.html")
        assert m["og:image"] == f"https://lacapillaoscura.es/{HERO}", s
        assert m["og:description"] == m["description"] and len(m["og:description"]) > 40, s
        assert m["og:image:alt"] and m["twitter:card"] == "summary_large_image", s
    assert (out / HERO).is_file()


def test_legal_pages_carry_no_draft_stamp(tmp_path):
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    for s in ("aviso-legal", "privacidad"):
        t = (out / s / "index.html").read_text(encoding="utf-8")
        assert "Borrador" not in t and "Texto provisional" not in t, s
