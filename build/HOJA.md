# La Hoja Parroquial — how to publish a web article

La Hoja Parroquial is the weekly web section of lacapillaoscura.es: `/hoja/` (index by week), one page per article
(`/hoja/<id>/`), a band on Inicio with the newest four, an RSS feed (`/hoja/feed.xml`), share cards for WhatsApp /
Instagram links, and the site's `sitemap.xml`. The menu shows **La Hoja** as soon as one article is live.

> **This repo is public: do not add an unpublished article here.** Commit it to `web-taller/hoja/<id>.json` of the private
> repo `vincent2580/lacapillaoscura-admin` (own covers in `web-taller/hoja/portadas/`; guide: `web-taller/README.md`). It is
> copied here by itself five days before its time.

**One article = one file**: `build/content/hoja/<id>.json`. Once it is on `main` here, it
goes live **by itself** at its `date` + `time` (Europe/Madrid): the clock (`clock.yml`) starts a rebuild at that
minute, and the page is online a couple of minutes later. Before that
nothing of it — page, picture, share card — is on the server.

```bash
python3 build/hoja_add.py check --data          # every article: ✓/✗, live (publicado) or scheduled (programado)
python3 build/hoja_add.py cover yonaka-nazca ~/Desktop/frame.jpg   # own photo -> 16:9 cover without EXIF
python3 build/build.py ... --today 2026-12-20 --out /tmp/site     # preview: every article dated <= that day
```

## Rules (same as the rest of the site)

- Words: Vincent's own (his captions, his notes) and facts the site already has. **No invented opinions**; where an
  opinion is needed, the article asks the reader (`pregunta` block).
- Pictures: only his own photos/videos (a frame is fine) or the site's walls. **No AI images, no faces in close-up.**
- Never his tickets or the concerts he goes to as a fan ("ya tengo entrada", "Mis entradas"…): `site_guard` refuses it.
- No video or audio hosted here, no embeds, no trackers: link to Instagram instead.
- Prices and times only from the agenda (it updates by itself); a concert not in the agenda shows date and sala only.

## The file

(The `//` notes are only for this guide: the real file is plain JSON.)

```json
{
  "id": "seis-templos-para-empezar",          // = file name; lowercase, digits, single "-"
  "date": "2026-12-18", "time": "19:30",       // goes live then (Madrid)
  "kind": "guia",                               // stamp + where "Más en …" points (table below)
  "title": "Seis templos para empezar en Madrid",          // 3–90 characters
  "dek": "Salas donde la música se vive de cerca: …",      // the line under the title (0–240)
  "cover": {"img": "wall-riviera", "alt": "Escenario de La Riviera…", "credit": "Foto: …"},
  "blocks": [ … ],                              // 1–40, see below
  "instagram": true,                            // optional: it also went out on Instagram (informative)
  "hidden": false                               // optional: true = never shown (pull an article without deleting it)
}
```

| `kind` | Stamp | "Más en …" |
|---|---|---|
| `semana` | Horario de misas | /agenda/ |
| `glosario` | Saber | /saber/ |
| `novedades` | Lo que suena | /lo-que-suena/ |
| `previa` | Previa | /agenda/ |
| `guia` | Guía de templos | /templos/ |
| `aviso` | Aviso | /tienda/ |
| `pregunta` | Pregunta | /cronicas/ |
| `nota` | Desde la capilla | /hoja/ |

**Cover**: `{"img": "wall-crowd" | "wall-resurrection" | "wall-rig" | "wall-riviera", "alt": …}` (the site's walls),
`{"img": "hoja/<name>", "alt": …, "credit": …}` (own photo made with `hoja_add.py cover <name> <photo>`), or
`{"word": "Glosario"}` (typographic cover, no photo). No cover = typographic with the stamp word ("Previa"…).

## Blocks

Text fields use the site's mini-format: blank line = new paragraph, `**negrita**`, `- ` lists, bare `https://` links.

| `t` | Keys | What it shows |
|---|---|---|
| `texto` | `text` | paragraphs (the first one of the article gets the red initial) |
| `titulo` | `text` | a heading inside the article |
| `cita` | `text`, `who`? | a pulled quote (his own words); `who` is printed under it, e.g. "La Capilla Oscura" |
| `templos` | `ids`, `notes`? | numbered cards of Templos (`p-…` ids from /templos/): address, barrio, maps, web, next concerts there. `notes: {"p-sala-nazca": "…"}` replaces the description |
| `semana` | `from`, `to`, `title`?, `max`?, `empty`? | the agenda between two dates (live: updates by itself), with "Toda la semana" for long runs |
| `discos` | `release_date`?, `items`? | albums of Lo que suena released that day (live feed); `items: [{"artist","album","year"}]` = fallback when the feed no longer lists them |
| `glosario` | `examples`? | the words of the chapel, each with the next plan of that kind |
| `concierto` | `title`, `date`, `templo`?, `event`?, `note`? | a date card with countdown ("Faltan N días"), the sala from Templos and, when the agenda has it (`event` id), its tickets/price |
| `pregunta` | `text`, `help`?, `subject`? | the question to the readers: answer on Instagram or by e-mail (`subject`) |
| `cronica` | `slug`, `text`? | link card to a crónica (cover, velas) |
| `mapa` | `text`? | "Los N templos, en tu móvil": My Maps, map, KML |
| `botones` | `items: [{"label","href"}]` | 1–4 buttons; `href` = `/…`, `https://…` or `@avisame @instagram @mymaps @kml @ics @email` |
| `edicion` | `text`? | the Edición 001 box (Avísame + Tienda) |

A broken article (unknown key, bad date, missing cover…) is left out with a warning in the rebuild log; a broken
block is dropped and the rest of the article published. Nothing in La Hoja can stop the rebuild of the site.

## The weekly routine

1. Sunday: write the week's articles (one per Instagram post works well: same words, web layout) with dates/times.
2. `python3 build/hoja_add.py check --data` → all ✓.
3. Preview with `--today <last day>`; commit to `web-taller/hoja/` of the private repo. Each one appears on its day; the Monday `semana` article is
   the Horario de misas of the week.
