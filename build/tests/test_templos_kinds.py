"""Templos kinds (R5, 21 Dec 2026): "ropa" = «Tienda de ropa» (own label, chip, legend, pin colour, CSV/KML), "tienda"
stays «Tienda de discos»; an unknown kind still falls back to "otro" = «Rincón»."""
import csv
import io
import re

from conftest import base_site, run_build

import maps_export as mx  # noqa: E402


def _site(**kinds):
    s = base_site()
    for t in s["templos"]:
        if t["id"] in kinds:
            t["kind"] = kinds[t["id"]]
    return s


def test_ropa_is_labelled_tienda_de_ropa_everywhere(tmp_path):
    r, out = run_build(tmp_path, _site(**{"p-la-rebelde-records": "ropa", "p-bajo-el-volcan": "zapateria"}))
    assert r.returncode == 0, r.stderr
    html = (out / "templos" / "index.html").read_text(encoding="utf-8")
    card = re.search(r'<li class="card tp" id="p-la-rebelde-records" data-kind="(\w+)">\s*<p class="tp-k"><span class="kind kind-(\w+)">([^<]+)</span>', html)
    assert card and card.groups() == ("ropa", "ropa", "Tienda de ropa")
    disc = re.search(r'id="p-ater-cosmo" data-kind="tienda">\s*<p class="tp-k"><span class="kind kind-tienda">([^<]+)</span>', html)
    assert disc and disc.group(1) == "Tienda de discos"
    unk = re.search(r'id="p-bajo-el-volcan" data-kind="(\w+)"', html)
    assert unk and unk.group(1) == "otro"
    # filter chip + map legend, in kind order (right after the record shops)
    chips = re.findall(r'<button type="button" class="chip" data-k="(\w+)"', html)
    assert chips.index("ropa") == chips.index("tienda") + 1
    assert re.search(r'data-k="ropa" aria-pressed="false"><i class="pin pin-ropa" aria-hidden="true"></i>Tiendas de ropa <span class="n">1</span>', html)
    assert '<li><i class="pin pin-ropa" aria-hidden="true"></i>Tiendas de ropa</li>' in html
    assert '"k": "ropa", "kl": "Tienda de ropa"' in html or '"k":"ropa","kl":"Tienda de ropa"' in html
    # pin / dot colours exist for the new kind (site CSS + map script)
    css = (out / "assets" / "site.css").read_text(encoding="utf-8") if (out / "assets" / "site.css").exists() else ""
    css = css or next(p.read_text(encoding="utf-8") for p in out.rglob("site*.css"))
    assert "--k-ropa:#D46FA6" in css and ".pin-ropa{background:var(--k-ropa)}" in css and ".kind-ropa::before" in css
    js = next(p.read_text(encoding="utf-8") for p in out.rglob("templos*.js"))
    assert 'ropa: "#D46FA6"' in js
    # CSV + KML exports
    rows = list(csv.DictReader(io.StringIO((out / "templos" / f"{mx.FILE_STEM}.csv").read_text(encoding="utf-8-sig"))))
    kind = {row["name"]: row["kind"] for row in rows}
    assert kind["La Rebelde Records"] == "Tienda de ropa" and kind["Ater Cosmo"] == "Tienda de discos"
    kml = (out / "templos" / f"{mx.FILE_STEM}.kml").read_text(encoding="utf-8")
    assert '<Style id="lco-ropa">' in kml and "<name>Tiendas de ropa</name>" in kml
    assert '<Data name="Tipo"><value>Tienda de ropa</value></Data>' in kml
    assert kml.count("<styleUrl>#lco-ropa</styleUrl>") == 1


def test_kml_colour_of_ropa():
    assert mx.KIND_META["ropa"] == ("Tienda de ropa", "Tiendas de ropa", "#D46FA6")
    assert mx.kml_color("#D46FA6").lower() == "ffa66fd4"  # KML is aabbggrr
    assert mx.KIND_META["tienda"][0] == "Tienda de discos"


def test_a_place_outside_the_city_carries_its_town_in_the_map_links_and_the_csv():
    t = {"id": "p-venom", "name": "Sala Venom", "kind": "sala", "area": "Coslada", "address": "C/ Uruguay 12",
         "approx": False, "lat": 40.42412, "lon": -3.5488}
    assert mx.query_text(t) == "Sala Venom, C/ Uruguay 12, Coslada, Madrid"
    assert mx.query_text({**t, "area": "Coslada (centro)"}) == "Sala Venom, C/ Uruguay 12, Coslada, Madrid"
    assert mx.query_text({**t, "approx": True}) == "Sala Venom, Coslada, Madrid"
    assert mx.query_text({**t, "area": "Malasaña"}) == "Sala Venom, C/ Uruguay 12, Madrid"
    assert "Coslada" in mx.google_url(t) and "Coslada" in mx.apple_url(t)
    row = next(csv.DictReader(io.StringIO(mx.csv_text([t], lambda _: []))))
    assert row["address"] == "C/ Uruguay 12, Coslada, Madrid"
