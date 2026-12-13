"""La Hoja Parroquial (build/hoja.py + build/content/hoja/*.json): web articles that go live by themselves."""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from conftest import BUILD, base_site, run_build, tree

import hoja as hj  # noqa: E402
import site_guard as sg  # noqa: E402

TEMPLO = "p-sala-nazca"          # in the fixture feed (1 Dec 2026)
CRONICA = "the-pretty-reckless-la-riviera-2026-11-09"  # build/content/cronicas.json


def art(aid="una-hoja-de-prueba", date="2026-12-01", time="10:00", kind="nota", blocks=None, **kw):
    a = {"id": aid, "date": date, "time": time, "kind": kind, "title": f"Hoja de prueba {aid}",
         "dek": "Entradilla de prueba.", "cover": {"word": "Prueba"},
         "blocks": blocks or [{"t": "texto", "text": "Primer párrafo de **prueba**.\n\n- uno\n- dos"}]}
    a.update(kw)
    return a


def write(d, *arts):
    d.mkdir(parents=True, exist_ok=True)
    for a in arts:
        (d / f"{a['id']}.json").write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return d


def build(tmp_path, hoja_dir, name="site", today=None):
    extra = ["--hoja-dir", str(hoja_dir)] + (["--today", today] if today else [])
    r, out = run_build(tmp_path, base_site(), name, extra=extra)
    assert r.returncode == 0, r.stderr
    rep = json.loads((tmp_path / f"{name}-report.json").read_text(encoding="utf-8"))
    return r, out, rep


ALL_BLOCKS = [
    {"t": "texto", "text": "Un párrafo con **negrita** y un enlace https://example.org/disco."},
    {"t": "titulo", "text": "Un ladillo"},
    {"t": "cita", "text": "Una cita de prueba.", "who": "La Capilla Oscura"},
    {"t": "templos", "ids": [TEMPLO, "p-no-existe"], "notes": {TEMPLO: "Nota propia del templo."}},
    {"t": "semana", "from": "2026-11-30", "to": "2026-12-06", "title": "Esta semana"},
    {"t": "semana", "from": "2026-12-07", "to": "2026-12-13", "title": "Se acerca", "max": 3},
    {"t": "discos", "items": [{"artist": "Banda de prueba", "album": "Disco de prueba", "year": 2026}]},
    {"t": "glosario"},
    {"t": "concierto", "title": "Banda de prueba", "date": "2027-03-17", "templo": TEMPLO},
    {"t": "pregunta", "text": "¿Cuál es tu disco?", "help": "Respuestas por Instagram.", "subject": "Mi disco"},
    {"t": "cronica", "slug": CRONICA, "text": "La crónica Nº 001."},
    {"t": "mapa"},
    {"t": "botones", "items": [{"label": "Ver la agenda", "href": "/agenda/"}, {"label": "Calendario", "href": "@ics"}]},
    {"t": "edicion"},
]


# ------------------------------------------------------------------ 1. not due yet: the site does not change
def test_articles_not_yet_due_change_nothing(tmp_path):
    _, out_empty, _ = build(tmp_path, tmp_path / "vacia", "a")
    d = write(tmp_path / "hoja", art(date="2026-12-02"), art("otra-hoja", date="2026-12-01", time="23:59"))
    _, out, rep = build(tmp_path, d, "b", today=None)
    # with --today 2026-12-01 every article dated <= that day is due: the 23:59 one is, the 2 Dec one is not
    assert rep["hoja"] == ["otra-hoja"] and [x[0] for x in rep["hoja_later"]] == ["una-hoja-de-prueba"]
    assert not (out / "hoja/una-hoja-de-prueba").exists()
    assert not (out / "assets/hoja/una-hoja-de-prueba-og.jpg").exists()
    d2 = write(tmp_path / "hoja2", art(date="2026-12-02"))
    _, out2, rep2 = build(tmp_path, d2, "c")
    assert rep2["hoja"] == []
    assert tree(out2) == tree(out_empty)
    assert not (out2 / "hoja").exists() and not (out2 / "assets/hoja.css").exists()
    home = (out2 / "index.html").read_text(encoding="utf-8")
    assert "/hoja/" not in home and "hoja.css" not in home


def test_due_key_uses_madrid_time_without_today():
    assert hj.due_key(None, False)[1] != "99:99"
    import datetime as dt
    assert hj.due_key(dt.date(2026, 12, 14), True) == ("2026-12-14", "99:99")


# ------------------------------------------------------------------ 2. due: index, article, home band, share card, feeds
def test_due_article_builds_every_block_and_the_section(tmp_path):
    d = write(tmp_path / "hoja", art("hoja-completa", kind="guia", blocks=ALL_BLOCKS),
              art("hoja-anterior", date="2026-11-30", kind="semana", cover={"img": "wall-crowd", "alt": "Público en un concierto"}))
    r, out, rep = build(tmp_path, d)
    assert rep["hoja"] == ["hoja-completa", "hoja-anterior"]
    assert "p-no-existe" in r.stderr  # unknown templo: warned and left out, the article stays
    page = (out / "hoja/hoja-completa/index.html").read_text(encoding="utf-8")
    for s in ("Un ladillo", "Una cita de prueba.", "Nota propia del templo.", "Sala Nazca", "Esta semana", "Se acerca",
              "Disco de prueba", "Vigilia", "Faltan", "¿Cuál es tu disco?", "The Pretty Reckless", "Templos",
              "Ver la agenda", "/agenda.ics", "Edición 001", 'property="og:image"', "application/ld+json",
              "/assets/hoja/hoja-completa-og.jpg", 'rel="canonical"'):
        assert s in page, s
    assert "p-no-existe" not in page
    assert page.count("Toca un plan para ver las entradas") == 1  # the how-to line once, not per week block
    idx = (out / "hoja/index.html").read_text(encoding="utf-8")
    assert idx.index("/hoja/hoja-completa/") < idx.index("/hoja/hoja-anterior/")  # newest first
    home = (out / "index.html").read_text(encoding="utf-8")
    assert "La Hoja Parroquial" in home and 'href="/hoja/"' in home and "/assets/hoja.css" in home
    assert (out / "assets/hoja.css").is_file()
    from PIL import Image
    with Image.open(out / "assets/hoja/hoja-completa-og.jpg") as im:
        assert im.size == (1200, 630) and im.format == "JPEG" and not im.info.get("exif")
    feed = ET.parse(out / "hoja/feed.xml").getroot()
    ns = {"a": "http://www.w3.org/2005/Atom"}
    assert [e.find("a:title", ns).text for e in feed.findall("a:entry", ns)] == \
        ["Hoja de prueba hoja-completa", "Hoja de prueba hoja-anterior"]
    sm = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert "https://lacapillaoscura.es/hoja/hoja-completa/" in sm and "/404" not in sm
    assert "Sitemap: https://lacapillaoscura.es/sitemap.xml" in (out / "robots.txt").read_text(encoding="utf-8")
    assert sg.check(out) == []


def test_share_cards_and_pages_are_deterministic(tmp_path):
    d = write(tmp_path / "hoja", art("hoja-estable", kind="previa", blocks=ALL_BLOCKS[:4]))
    _, out1, _ = build(tmp_path, d, "a")
    _, out2, _ = build(tmp_path, d, "b")
    assert tree(out1) == tree(out2)


# ------------------------------------------------------------------ 3. a broken article never stops the rebuild
@pytest.mark.parametrize("bad", [
    {"autor": "x"},                              # unknown key
    {"kind": "opinion"},                         # unknown kind
    {"time": "25:00"},                           # not a time
    {"cover": {"img": "wall-nope", "alt": "x"}},  # unknown wall
    {"cover": {"img": "hoja/no-existe", "alt": "Una foto"}},
    {"blocks": [{"t": "video", "url": "https://example.org"}]},  # only block unusable
], ids=["key", "kind", "time", "wall", "missing-cover", "no-usable-block"])
def test_bad_article_is_left_out_and_the_rest_builds(tmp_path, bad):
    d = write(tmp_path / "hoja", art("hoja-buena"), {**art("hoja-mala"), **bad})
    r, out, rep = build(tmp_path, d)
    assert rep["hoja"] == ["hoja-buena"] and "hoja-mala" in r.stderr
    assert (out / "hoja/hoja-buena/index.html").is_file() and not (out / "hoja/hoja-mala").exists()


def test_hidden_and_refused_text_are_left_out(tmp_path):
    d = write(tmp_path / "hoja", art("hoja-oculta", hidden=True),
              art("hoja-con-fuga", blocks=[{"t": "texto", "text": "Ya tengo entrada comprada para el concierto."}]),
              art("hoja-buena"))
    r, out, rep = build(tmp_path, d)
    assert rep["hoja"] == ["hoja-buena"]
    assert not (out / "hoja/hoja-oculta").exists() and not (out / "hoja/hoja-con-fuga").exists()
    assert "hoja-con-fuga" in r.stderr


def test_bad_block_is_dropped_but_the_article_stays(tmp_path):
    d = write(tmp_path / "hoja", art("hoja-con-bloque-malo", blocks=[
        {"t": "texto", "text": "Párrafo bueno."}, {"t": "botones", "items": [{"label": "Mal", "href": "javascript:x"}]}]))
    r, out, rep = build(tmp_path, d)
    assert rep["hoja"] == ["hoja-con-bloque-malo"] and "block left out" in r.stderr
    page = (out / "hoja/hoja-con-bloque-malo/index.html").read_text(encoding="utf-8")
    assert "Párrafo bueno." in page and "javascript:" not in page


# ------------------------------------------------------------------ 4. the articles in the repo
def test_shipped_articles_are_valid_and_build(tmp_path):
    files = sorted(hj.CONTENT.glob("*.json"))
    assert files, "no articles in build/content/hoja"
    for f in files:
        a = json.loads(f.read_text(encoding="utf-8"))
        assert hj.check_article(a, f.stem) == a["blocks"], f.name  # every block usable
        assert not any(sg.leak_hit(s) for s in hj.strings_of(a)), f.name
    last = max(json.loads(f.read_text(encoding="utf-8"))["date"] for f in files)
    r, out, rep = build(tmp_path, hj.CONTENT, today=last)
    assert len(rep["hoja"]) == len(files) and "! hoja" not in r.stderr, r.stderr
    assert sg.check(out) == []
    cli = subprocess.run([sys.executable, "-B", str(BUILD / "hoja_add.py"), "check", "--data"], capture_output=True,
                         text=True)
    assert cli.returncode == 0, cli.stdout + cli.stderr
