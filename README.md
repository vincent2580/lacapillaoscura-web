# lacapillaoscura.es

Web de **La Capilla Oscura (LCO)**: horario de misas (conciertos de rock, metal y cultura oscura en Madrid), lo que
suena, crónicas, saber, templos y tienda. Colto a la música.

- The site is static and rebuilt **every 20 minutes** by `.github/workflows/build-pages.yml` (started on time by
  `.github/workflows/clock.yml`, since GitHub drops most scheduled runs) from La Sacristía's two
  public feeds: `https://sacristia.lacapillaoscura.es/public/agenda.json` and `.../public/site.json`. They contain
  only public information (confirmed events, public data of the places, album titles and ratings).
- `build/` is the generator (Python + Jinja2, `build/README.md`). The repo root is the published site.
- **This repo is public.** Unpublished articles, texts and designs go to `web-taller/` of the private repo
  `vincent2580/lacapillaoscura-admin`, never here.
- **La Hoja Parroquial** (`/hoja/`): the weekly articles, one JSON file each in `build/content/hoja/`, live at their own
  date and time (guide: `build/HOJA.md`). RSS: `/hoja/feed.xml`.
- Calendar subscriptions keep working: `/agenda.ics`, `/agenda.json`, `/ics/<id>.ics`.
- Templos for map apps: `/templos/LCO-Templos-Madrid.kml` (also `.kmz`, `.csv`).
- No cookies, no analytics, no third-party requests (the OpenStreetMap tiles load only after "Abrir el mapa").

Contacto: info@lacapillaoscura.es · Instagram [@lacapillaoscura](https://www.instagram.com/lacapillaoscura/)
