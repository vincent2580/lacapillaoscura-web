"""What makes the site easy to use and to pass on (23 Dec 2026): the ticket of Inicio, link previews of every section,
/citacion/ and /mis-misas/ (pictures drawn in the browser), Templos as a filterable list, sitemap without legal pages."""
import html
import json
import re

from PIL import Image

from conftest import FIX, TODAY, base_site, run_build

SECTIONS = ("templos", "cronicas", "lo-que-suena", "saber", "tienda", "sobre", "citacion", "mis-misas")


def _page(out, name):
    return (out / name).read_text(encoding="utf-8")


def _build(tmp_path, extra=()):
    r, out = run_build(tmp_path, base_site(), extra=extra)
    assert r.returncode == 0, r.stderr
    return out


def test_every_section_has_a_link_preview(tmp_path):
    out = _build(tmp_path)
    for s in SECTIONS:
        page = _page(out, f"{s}/index.html")
        tags = dict(re.findall(r'<meta property="(og:[a-z_:]+)" content="([^"]+)"', page))
        assert tags["og:url"].endswith(f"/{s}/") and tags["og:title"] and tags["og:description"], s
        card = out / tags["og:image"].split("/", 3)[3]
        assert card.stat().st_size < 600_000, s  # WhatsApp drops bigger ones
        with Image.open(card) as im:
            assert im.size == (1200, 630), s


def test_sitemap_lists_the_new_pages_and_no_noindex_page(tmp_path):
    out = _build(tmp_path)
    urls = re.findall(r"<loc>https://lacapillaoscura\.es([^<]+)</loc>", _page(out, "sitemap.xml"))
    assert {"/citacion/", "/mis-misas/", "/templos/"} <= set(urls)
    for u in urls:
        assert 'content="noindex"' not in _page(out, u.lstrip("/") + "index.html"), u


def test_ticket_prints_the_next_day_with_plans_once(tmp_path):
    out = _build(tmp_path)
    home = _page(out, "index.html")
    ticket = home[home.index('class="tk"'):home.index("</section>", home.index('class="tk"'))]
    on_ticket = re.findall(r'href="/agenda/#e-([^"]+)"', ticket)
    events = {e["id"]: e for e in json.loads(_page(out, "agenda.json"))["events"]}
    day = min(e["date"] for e in events.values() if e["date"] >= TODAY and not e["date_end"])
    assert 1 <= len(on_ticket) <= 4 and {events[i]["date"] for i in on_ticket} == {day}
    assert ("Hoy hay misa" in ticket) == (day == TODAY)
    week = home[home.index('class="card c-week"'):home.index("</section>", home.index('class="card c-week"'))]
    assert not set(on_ticket) & set(re.findall(r'href="/agenda/#e-([^"]+)"', week.split("Esta semana")[-1]))
    assert 'class="row past"' not in week  # a ★ that already happened is no advice
    surprise = json.loads(re.search(r'id="lco-planes">(.*?)</script>', home, re.S).group(1))
    assert surprise and all(events[p["i"]]["date"] >= TODAY for p in surprise)


def test_a_plan_in_the_small_hours_belongs_to_the_night_before(tmp_path):
    """New Year's Eve: the parties are dated 1 January, 01:00, and they are what is on tonight."""
    feed = json.loads((FIX / "agenda.json").read_text(encoding="utf-8"))
    party = {**next(e for e in feed["events"] if not e.get("date_end")), "id": "e-fiesta", "title": "Fiesta de madrugada",
             "date": "2026-12-02", "time": "01:00", "pick": False}
    feed["events"].append(party)
    agenda = tmp_path / "agenda-fiesta.json"
    agenda.write_text(json.dumps(feed, ensure_ascii=False), encoding="utf-8")
    shown = {}
    for day in ("2026-12-01", "2026-12-02"):
        r, out = run_build(tmp_path, base_site(), out_name=day, agenda=agenda, extra=("--today", day))
        assert r.returncode == 0, r.stderr
        home = _page(out, "index.html")
        shown[day] = home[home.index('class="tk"'):home.index("</section>", home.index('class="tk"'))]
        plans = json.loads(re.search(r'id="lco-planes">(.*?)</script>', home, re.S).group(1))
        assert ("e-fiesta" in [p["i"] for p in plans]) == (day == "2026-12-01")
    assert "Hoy hay misa" in shown["2026-12-01"] and "martes 1 de diciembre" in shown["2026-12-01"]
    assert "Fiesta de madrugada" in shown["2026-12-01"] and "01:00 (madrugada)" in shown["2026-12-01"]
    assert "Fiesta de madrugada" not in shown["2026-12-02"]


def test_at_twenty_past_midnight_the_party_of_one_is_still_to_come():
    import datetime as dt

    import build
    weeks = [{"days": [{"past": False, "rows": [{"id": "a", "date": "2026-12-25", "time": "01:00"},
                                                {"id": "b", "date": "2026-12-25", "time": "20:30"}]},
                       {"past": False, "rows": [{"id": "c", "date": "2026-12-26", "time": "00:30"}]}]}]
    ids = lambda now: [(r["id"], r["late"]) for r in build.ticket_of(weeks, dt.date(2026, 12, 25), now)["rows"]]
    assert ids("00:20") == [("a", False), ("b", False), ("c", True)]
    assert ids("12:00") == [("b", False), ("c", True)]
    assert build.ticket_of([], dt.date(2026, 12, 25), "12:00") is None


def test_summons_offers_every_plan_ahead(tmp_path):
    out = _build(tmp_path)
    page = _page(out, "citacion/index.html")
    opts = re.findall(r'<option value="([^"]+)" data-que="([^"]*)" data-donde="([^"]+)" data-cuando="([^"]+)" data-precio="([^"]*)">', page)
    events = {e["id"]: e for e in json.loads(_page(out, "agenda.json"))["events"]}
    assert {o[0] for o in opts} == {i for i, e in events.items() if (e["date_end"] or e["date"]) >= TODAY}
    for i, title, _, when, _ in opts:
        assert html.unescape(title) == events[i]["title"]
        assert when.startswith("cualquier día hasta el " if events[i]["date_end"] not in (None, events[i]["date"])
                               else ("el ", "la noche del "))
    assert "date_end" not in page and page.index("Esta semana") < page.index("Varios días")
    agenda = _page(out, "agenda/index.html")
    linked = set(re.findall(r'href="/citacion/#e-([^"]+)"', agenda))
    assert {o[0] for o in opts} <= linked


def test_summons_names_the_night():
    import build
    say = lambda date, time: build.summons_when({"date": date, "time": time})
    assert say("2026-12-26", "23:59") == "el sábado 26 de diciembre a las 23:59"
    assert say("2026-12-25", "01:00") == "la noche del jueves 24 de diciembre a la 01:00"
    assert say("2027-01-01", "00:30") == "la noche del jueves 31 de diciembre a las 00:30"
    assert say("2026-12-26", None) == "el sábado 26 de diciembre"


def test_pictures_are_drawn_here_and_nothing_is_sent(tmp_path):
    out = _build(tmp_path)
    for name in ("citacion", "mis-misas"):
        page = html.unescape(_page(out, f"{name}/index.html"))
        assert "default-src 'self'" in page and " action=" not in page and "lo que escribes no se envía" in page
        for ref in re.findall(r'data-(?:paper|mark)="/([^"]+)"', page):
            assert (out / ref).is_file()
    for js in ("lienzo.js", "citacion.js", "mis-misas.js", "inicio.js"):
        code = _page(out, f"assets/{js}")
        assert not re.search(r"fetch\(|XMLHttpRequest|sendBeacon|localStorage|sessionStorage|document\.cookie|https?://", code), js


def test_recap_year_and_season(tmp_path):
    for day, year, on_home in (("2026-12-23", 2026, False), ("2026-12-28", 2026, True), ("2027-01-05", 2026, True),
                               ("2027-01-10", 2026, True), ("2027-01-11", 2026, False), ("2027-02-10", 2027, False)):
        r, out = run_build(tmp_path, base_site(), out_name=day, extra=("--today", day, "--allow-empty"))
        assert r.returncode == 0, r.stderr
        assert f"Mis misas de {year}" in _page(out, "mis-misas/index.html"), day
        assert ('href="/mis-misas/"' in _page(out, "index.html")) == on_home, day
    assert "https://www.instagram.com/lacapillaoscura/" in _page(out, "mis-misas/index.html").split("<footer")[0]  # who to mention


def test_templos_are_a_list_with_filters_before_the_map(tmp_path):
    out = _build(tmp_path)
    page = _page(out, "templos/index.html")
    cards = re.findall(r'<li class="card tp" id="(p-[^"]+)"', page)
    details = re.findall(r'<details data-zone="([^"]+)" data-styles="([^"]*)">', page)
    assert len(cards) == len(details) == len(base_site()["templos"])
    zones = re.findall(r"<option>([^<]+)</option>", page[page.index("data-tp-zone"):page.index("</select>")])
    assert set(zones) == {z for z, _ in details}
    assert page.index("data-tp-any") < page.index('id="map"') < page.index('class="tp-grid"')


def test_templos_are_grouped_by_kind_with_the_next_misa_first(tmp_path):
    out = _build(tmp_path)
    page = _page(out, "templos/index.html")
    groups = re.findall(r'<section class="tp-g( cut)?" data-g="(\w+)".*?data-g-n>(\d+)</span>(.*?)</section>', page, re.S)
    chips = re.findall(r'data-k="(\w+)" aria-pressed="false">.*?<span class="n">(\d+)</span>', page)
    assert [(k, n) for _, k, n, _ in groups] == chips
    for cut, kind, n, body in groups:
        cards = re.findall(r'<li class="card tp" id="p-[^"]+" data-kind="(\w+)".*?</li>\s*(?=<li class="card tp"|</ul>)', body, re.S)
        assert cards == [kind] * int(n)
        # a button only when it opens three or more
        assert bool(cut) == ("data-g-more" in body) == (int(n) > 8)
        soon = ["Próxima misa" in c for c in body.split('<li class="card tp"')[1:]]
        assert soon == sorted(soon, reverse=True), kind
    assert f">Ver las {dict(chips)['sala']} salas</button>" in page
    css = _page(out, "assets/site.css") if (out / "assets/site.css").exists() else next(out.rglob("site*.css")).read_text(encoding="utf-8")
    import build
    assert f"nth-child(n+{build.TEMPLOS_FIRST + 1})" in css


def test_a_closed_templo_is_marked_so_the_surprise_button_skips_it(tmp_path):
    site = base_site()
    site["templos"][0]["status"] = "cerrado"
    r, out = run_build(tmp_path, site, extra=("--today", "2026-12-23", "--allow-empty"))
    assert r.returncode == 0, r.stderr
    page = _page(out, "templos/index.html")
    closed = re.findall(r'<li class="card tp" id="p-([^"]+)" data-kind="\w+" data-cerrado>', page)
    assert closed == [site["templos"][0]["id"].removeprefix("p-")]


def test_zones():
    import build
    assert build.zone_of("Embajadores (La Latina)") == build.zone_of("La Latina") == "Lavapiés, La Latina y Embajadores"
    assert build.zone_of("Latina (Alto de Extremadura)") == "Carabanchel, Latina, Usera y Arganzuela"
    assert build.zone_of("Conde Duque / Malasaña") == "Malasaña y Conde Duque"
    assert build.zone_of("Puente de Vallecas") == "Vallecas"
    assert build.zone_of("Tetuán (Azca)") == "Tetuán, Azca y Chamartín"
    assert build.zone_of("Vicálvaro") == build.zone_of("") == "Más barrios"
