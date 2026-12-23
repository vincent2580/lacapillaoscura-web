"""Share tags (og:*): every section page has a picture and a description; the week picture is only used in its own week."""
import html
import json
import re
import shutil
import subprocess
import sys

import pytest
from conftest import FIX, REPO, TODAY, base_site, run_build

SECTIONS = ("templos", "saber", "sobre", "cronicas", "lo-que-suena", "tienda")
HERO = "assets/img/wall-riviera-color-1080.jpg"


def metas(page):
    t = page.read_text(encoding="utf-8")
    return {k: html.unescape(v) for k, v in re.findall(r'<meta (?:property|name)="([^"]+)" content="([^"]*)">', t)}


def test_section_pages_have_share_picture_and_description(tmp_path):
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    for s in SECTIONS:
        m = metas(out / s / "index.html")
        assert m["og:image"] == f"https://lacapillaoscura.es/assets/img/og/{s}.jpg", s  # each section has its own card
        assert (out / f"assets/img/og/{s}.jpg").is_file(), s
        assert m["og:description"] == m["description"] and len(m["og:description"]) > 40, s
        assert m["og:image:alt"] and m["twitter:card"] == "summary_large_image", s


def test_legal_pages_carry_no_draft_stamp(tmp_path):
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    for s in ("aviso-legal", "privacidad"):
        t = (out / s / "index.html").read_text(encoding="utf-8")
        assert "Borrador" not in t and "Texto provisional" not in t, s


# ---------------------------------------------------------------- the week picture (og-semana.jpg) of Inicio and Agenda
WEEK, OLD_WEEK = "2026-11-30", "2026-11-23"  # TODAY = Tue 1 Dec 2026


def png(tmp_path, color=(90, 10, 10)):
    from PIL import Image
    p = tmp_path / "week.png"
    Image.new("RGB", (1080, 1350), color).save(p)
    return p


@pytest.mark.parametrize("extra, uses_week", [
    (["--og-image", "IMG", "--og-image-week", WEEK], True),
    (["--og-image", "IMG", "--og-image-week", OLD_WEEK, "--og-keep-week", OLD_WEEK], False),
    (["--og-image", "IMG", "--og-image-week", "", "--og-keep-week", ""], False),
    (["--og-keep-week", WEEK], True),        # nothing fetched, the published one is of this week
    (["--og-keep-week", OLD_WEEK], False),   # nothing fetched on a new week
])
def test_week_picture_only_in_its_own_week(tmp_path, extra, uses_week):
    keep = tmp_path / "keep.jpg"  # not the repo's: og-semana.jpg is not published in weeks without a picture
    from PIL import Image
    Image.new("RGB", (1080, 1350)).save(keep, "JPEG")
    img = str(png(tmp_path))
    r, out = run_build(tmp_path, base_site(), extra=["--og-keep", str(keep), *[img if x == "IMG" else x for x in extra]])
    assert r.returncode == 0, r.stderr
    assert (out / "assets/og-semana.jpg").exists() is uses_week
    for page in ("index.html", "agenda/index.html"):
        m = metas(out / page)
        assert m["og:image"].endswith("/assets/og-semana.jpg" if uses_week else "/" + HERO)
        assert ("30 nov" in m["og:image:alt"]) is uses_week, m["og:image:alt"]


@pytest.mark.parametrize("img_week, uses_week", [(WEEK, True), (OLD_WEEK, False)])
def test_rebuild_sh_reads_the_week_of_the_fetched_picture(tmp_path, img_week, uses_week):
    """La Sacristía keeps answering with an old picture when the new week has none (fault of 21-23 Dec 2026)."""
    repo = tmp_path / "repo"
    shutil.copytree(REPO, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    (repo / "agenda.json").write_text('{"week": {"start": "%s"}}' % OLD_WEEK, encoding="utf-8")
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "curl").write_text(f"""#!/bin/bash
while [ $# -gt 0 ]; do [ "$1" = -o ] && cp "{png(tmp_path)}" "$2"; shift; done
printf %s "https://media.example/gallery/weekly/{img_week}/LCO-T11-semana-feed.png?X-Sig=a/weekly/2020-01-01/b"
""", encoding="utf-8")
    (fake / "curl").chmod(0o755)
    sf = tmp_path / "site.json"
    sf.write_text(json.dumps(base_site()), encoding="utf-8")
    env = {"PATH": f"{fake}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(tmp_path), "PY": sys.executable,
           "MODE": "artifact", "WORK": str(tmp_path / "work"), "SOURCE_FILE": str(FIX / "agenda.json"),
           "SITE_FILE": str(sf), "BUILD_ARGS": f"--today {TODAY}", "WEEK_IMAGE_URL": "https://x.example/week-image",
           "ACCEPT_SHRINK": "1"}
    r = subprocess.run(["bash", "build/rebuild.sh"], cwd=repo, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"(week {img_week})" in r.stdout and "X-Sig" not in r.stdout + r.stderr
    assert (tmp_path / "work/site/assets/og-semana.jpg").exists() is uses_week
