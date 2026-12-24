# build/ — generator of lacapillaoscura.es (v2)

```bash
python -m pip install --require-hashes -r build/requirements.txt
python build/build.py --source-url https://sacristia.lacapillaoscura.es/public/agenda.json \
                      --site-url https://sacristia.lacapillaoscura.es/public/site.json --out /tmp/site
python build/site_guard.py /tmp/site .        # last check against the published site (repo root)
bash build/rebuild.sh                         # what the workflow runs (MODE=branch|artifact, see the header)
```

| File | What |
|---|---|
| `build.py` | the site: pages, agenda files, Templos KML/KMZ/CSV, `sitemap.xml`. Fetches and checks both feeds before writing anything (exit 3 = feed unusable, nothing written). Default = public mode: any block whose text is still a placeholder is left out (exit 4 if one slips through); `--preview` shows them |
| `lco_agenda.py` | the v1 agenda builder, vendored unchanged except two default paths (so `agenda.json`, `agenda.ics`, `ics/<id>.ics` keep their exact format) |
| `maps_export.py` | Google Maps / Apple Maps links, KML/KMZ/CSV |
| `site_guard.py` | refuses a build with missing pages, private fields, placeholders, a broken KML or a big unexplained shrink; noticias rules (every `<img>` local, nothing from sacristia.*, no e-mail but info@, news photos JPEG without EXIF and used, /noticias/ complete) |
| `noticias.py` | optional feed keys `noticias` + `textos` (contract §15.3.5, closed shapes), the mini-format renderer (same as La Sacristía's Bitácora), news photos: paced download from `/public/news-photo/<id>?h=`, checks, cache by `<id>-<h>.jpg` (`--photo-cache`; rebuild.sh passes the published `assets/noticias/`) |
| `tests/` | `python -m pytest build/tests` (fixtures = the public prod feeds of 1 Dec 2026; a feed without the new keys must build the published site byte for byte) |
| `hoja.py`, `hoja_add.py` | **La Hoja Parroquial** (`/hoja/`): web articles in `content/hoja/<id>.json`, each live at its own date and time (Europe/Madrid) with the next rebuild; blocks drawn from the site's data (Templos, agenda, Lo que suena, crónicas), share cards drawn here (Pillow, site fonts, no EXIF), `/hoja/feed.xml`. Nothing of an article is on the server before its time; a broken one is left out, never stops the rebuild. Guide: `HOJA.md` |
| `clock.py` | run by `.github/workflows/clock.yml`: GitHub drops most runs of the 20-minute schedule (2–3 runs a day in practice), so a sleeping job starts build-pages itself (workflow_dispatch) every 20 min and at the minute each La Hoja article is due, then hands over to the next clock run after 5 h 40 min. `python3 build/clock.py --plan` shows the next ticks |
| `site-config.json` | `MYMAPS_URL`: the public Google My Maps link of "LCO · Templos de Madrid" (empty = downloads only) |
| `content/` | the crónica and manifesto texts exactly as published on Instagram; `textos.json` = page texts by id (empty = not shown) |
| `static/lienzo.js` + `papel.css` | **pictures to share, drawn on the visitor's device** (canvas, no requests, nothing stored): `/citacion/` (a plan of the agenda + a name; `/citacion/#e-<id>` comes chosen from the agenda) and `/mis-misas/` (the year in concerts; on Inicio from 26 Dec to 10 Jan). `papel.css` also dresses the ticket of Inicio («Hoy hay misa») |
| `static/img/og/<section>.jpg` | link-preview cards (1200×630) of the section pages (`share_card()` in `build.py`); `inicio.jpg` is the one of every page without its own |
| `static/img/monje-goya-520.png` | the figure on the cover of Inicio: the hooded man of Goya's Capricho 3, «Que viene el coco» (1799, public domain), bone and nothing else. The brand guide wants Goya's figures untouched: scale it, never redraw it |
| `tpl/`, `static/` | templates (`noticias.html.j2`, `noticia.html.j2` only when there is news; `hoja*.j2` + `hoja.css` + `static/hoja/` covers only once an article is live), CSS/JS (`feed.css` only when the feed brings news or page texts), fonts (SIL OFL, licences included), Leaflet 1.9.4 (BSD-2), images cut from published posts |
