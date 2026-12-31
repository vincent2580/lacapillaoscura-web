"""Inicio: the week card lists the week's own plans (not only the picks), so a quiet week never looks empty."""
import re

from conftest import base_site, run_build


def test_week_card_lists_the_weeks_plans_and_mutes_empty_days(tmp_path):
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    home = (out / "index.html").read_text(encoding="utf-8")
    card = home[home.index('class="card c-week"'):home.index("</section>", home.index('class="card c-week"'))]
    heads = re.findall(r'<h3 class="mini-h">(.*?)</h3>', card)
    assert "Esta semana" in heads[1:]
    more = card[card.index("Esta semana"):]
    ids = re.findall(r'href="/agenda/#e-([^"]+)"', more)
    picks = re.findall(r'href="/agenda/#e-([^"]+)"', card[:card.index("Esta semana")])
    assert 1 <= len(ids) <= 5 and not set(ids) & set(picks)
    days = re.findall(r'<li class="([^"]*)"><a href="/agenda/#d-[^"]+">(.*?)</a></li>', card)
    assert len(days) == 7
    for cls, body in days:  # day strip: a day without plans is muted ("–"), never a red "0"
        assert ('aria-hidden="true">–</span>' in body) == ("zero" in cls)
    assert '<span class="s-c">0</span>' not in card


def test_cover_has_the_name_the_figure_and_its_credit(tmp_path):
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    home = (out / "index.html").read_text(encoding="utf-8")
    hero = home[home.index('<section class="hero hg"'):home.index("</section>")]
    title = re.search(r"<h1[^>]*>(.*?)</h1>", hero).group(1)
    assert re.sub(r"<[^>]+>", "", title) == "La Capilla Oscura"  # the flame on the i is only paint: the name stays whole
    for img in re.findall(r'<img[^>]*src="/([^"]+)"', hero):
        assert (out / img).is_file(), img
    assert "Colto a la música" in hero
    assert "Capricho 3" in (out / "aviso-legal/index.html").read_text(encoding="utf-8")
