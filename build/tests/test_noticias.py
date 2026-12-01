"""Contract §15.3.5 / §15.3.7: optional closed keys noticias + textos, news pages, photos, textos override, guard."""
import json
import re
import subprocess
import sys

import pytest

from conftest import BUILD, FIX, REPO, base_site, h16, jpeg, noticia, run_build, tree

import noticias as nx  # noqa: E402
import site_guard as sg  # noqa: E402


# ------------------------------------------------------------------ 1. without the new keys: nothing changes
def test_feed_without_and_with_empty_new_keys_build_the_same_site(tmp_path):
    r1, out1 = run_build(tmp_path, base_site(), "a")
    assert r1.returncode == 0, r1.stderr
    site = base_site()
    site["noticias"], site["textos"] = [], {}
    r2, out2 = run_build(tmp_path, site, "b")
    assert r2.returncode == 0, r2.stderr
    assert tree(out1) == tree(out2)
    assert not (out1 / "noticias").exists() and not (out1 / "assets/feed.css").exists()
    assert not (out1 / "assets/noticias").exists()
    home = (out1 / "index.html").read_text(encoding="utf-8")
    assert "/noticias/" not in home and "Últimas noticias" not in home and "feed.css" not in home
    assert sg.check(out1) == []


def test_feed_without_new_keys_matches_the_published_site(tmp_path):
    """The repo root holds the site published from the same feed on the same day: byte-identical."""
    r, out = run_build(tmp_path, base_site())
    assert r.returncode == 0, r.stderr
    pub = {k: v for k, v in tree(REPO).items()
           if not k.startswith((".git/", "build/", ".github/")) and k not in ("README.md", ".gitignore")}
    new = tree(out)
    if json.loads(pub["agenda.json"])["updated"] != "2026-12-01":
        pytest.skip("the repo root is no longer the 1 Dec build of the fixture feed")
    assert sorted(new) == sorted(pub)
    assert [k for k in new if new[k] != pub[k]] == []


# ------------------------------------------------------------------ 2. closed shapes (CR-P23-WEB-1 rule): exit 3
@pytest.mark.parametrize("mutate", [
    lambda s: s.update(cronicas=[]),
    lambda s: s.update(noticias={"a": 1}),
    lambda s: s.update(textos=[]),
    lambda s: s.update(textos={"sobre.otro": "x"}),
    lambda s: s.update(noticias=[{**noticia(), "author": "madre"}]),
    lambda s: s.update(noticias=[{**noticia(), "source": "publicar"}]),
    lambda s: s.update(noticias=[{**noticia(), "published_at": "2026-12-02T10:15:00+01:00"}]),
    lambda s: s.update(noticias=[noticia(photo={"url": "x", "w": 1, "h": 1, "alt": "", "key": "web/x/photo.jpg"})]),
    lambda s: s.update(noticias=[noticia(link={"label": "a", "url": "https://a.es", "by": "vincent"})]),
    lambda s: s.update(noticias=[noticia(event={"date": "2026-12-06", "title": "t", "venue": "v", "id": "e-1"})]),
], ids=["top-key", "noticias-not-list", "textos-not-object", "texto-unknown-id", "author", "source", "published_at",
        "photo-key", "link-key", "event-key"])
def test_unknown_keys_refuse_the_feed(tmp_path, mutate):
    site = base_site()
    mutate(site)
    r, out = run_build(tmp_path, site)
    assert r.returncode == 3, r.stderr
    assert not out.exists()


def test_bad_items_are_skipped_not_published(tmp_path):
    site = base_site()
    site["noticias"] = [
        noticia(nid="n-20261203-0900-01", slug="buena", title="Buena"),
        noticia(nid="n-20261203-0800-01", slug="buena", title="Slug repetido"),
        noticia(nid="n-20261203-0700-01", slug="Mal Slug", title="Slug malo"),
        noticia(nid="x-1", slug="id-malo", title="Id malo"),
        noticia(nid="n-20261203-0600-01", slug="correo", title="Correo", body="escribe a alguien@gmail.com"),
        noticia(nid="n-20261203-0500-01", slug="hueco", title="Hueco", body="[tu texto: algo]"),
        noticia(nid="n-20261203-0400-01", slug="culto", title="Culto a la música"),
        noticia(nid="n-20261203-0300-01", slug="larga", title="x" * 121),
        noticia(nid="n-20261203-0200-01", slug="http", title="Enlace", link={"label": "a", "url": "http://a.es"}),
        noticia(nid="n-20261203-0100-01", slug="info-ok", title="Escribe a info@lacapillaoscura.es"),
    ]
    r, out = run_build(tmp_path, site)
    assert r.returncode == 0, r.stderr
    pages = sorted(p.name for p in (out / "noticias").iterdir() if p.is_dir())
    assert pages == ["buena", "info-ok"]
    assert len(re.findall(r"noticia #\d+ skipped", r.stderr)) == 8
    assert sg.check(out) == []


# ------------------------------------------------------------------ 3. news pages + photos
def test_news_pages_home_block_nav_and_photos(tmp_path, photo_server):
    site = base_site()
    items = []
    for i in range(5):
        nid = f"n-2026120{5 - i}-1015-0{i}"
        ph = photo_server.add(nid, jpeg(color=(30 + i, 20, 20))) if i != 2 else None
        items.append(noticia(nid=nid, slug=f"noticia-{i}", title=f"Noticia {i} <b>no html</b>", date=f"2026-12-0{5 - i}",
                             photo=ph, link={"label": "Escúchalo", "url": "https://bandcamp.com/x"} if i == 0 else None,
                             event={"date": "2026-12-04", "title": "Concierto de prueba", "venue": "Sala X"}
                             if i == 0 else None))
    site["noticias"] = items
    r, out = run_build(tmp_path, site, extra=["--photo-origin", photo_server.origin, "--photo-pace", "0"])
    assert r.returncode == 0, r.stderr
    assert sg.check(out) == []
    # pages
    idx = (out / "noticias/index.html").read_text(encoding="utf-8")
    for i in range(5):
        assert f'href="/noticias/noticia-{i}/"' in idx
        assert (out / f"noticias/noticia-{i}/index.html").is_file()
    assert idx.index("noticia-0") < idx.index("noticia-4")  # newest first (feed order)
    assert "&lt;b&gt;no html&lt;/b&gt;" in idx and "<b>no html</b>" not in idx
    # Inicio: 3 newest, nav entry on every page, feed.css linked
    home = (out / "index.html").read_text(encoding="utf-8")
    block = home[home.index('class="card c-news"'):home.index("</section>", home.index('class="card c-news"'))]
    assert "Últimas noticias" in block and block.count('class="nw-it') == 3
    assert "noticia-0" in block and "noticia-3" not in block
    assert 'class="wrap dash has-news"' in home
    for page in ("index.html", "agenda/index.html", "templos/index.html", "noticias/noticia-1/index.html"):
        txt = (out / page).read_text(encoding="utf-8")
        assert '<a href="/noticias/"' in txt and "/assets/feed.css" in txt
    assert (out / "assets/feed.css").is_file()
    # item page: og image, share, link, event, mini-format
    one = (out / "noticias/noticia-0/index.html").read_text(encoding="utf-8")
    name = f"n-20261205-1015-00-{h16(photo_server.photos['n-20261205-1015-00'])}.jpg"
    assert f'<meta property="og:image" content="https://lacapillaoscura.es/assets/noticias/{name}">' in one
    assert f'src="/assets/noticias/{name}"' in one and (out / "assets/noticias" / name).is_file()
    assert "https://wa.me/?text=" in one and 'class="btn ghost js-share"' in one
    assert 'href="https://bandcamp.com/x" rel="noopener external" target="_blank">Escúchalo' in one
    assert "En la agenda" in one and 'href="/agenda/#d-2026-12-04"' in one and "Sala X" in one
    assert "<strong>negrita</strong>" in one and '<ul class="rt-ul"><li>uno</li><li>dos</li></ul>' in one
    assert 'href="https://example.org/disco"' in one and "disco</a>." in one.replace('<span class="sr"> (abre en otra pestaña)</span>', "")
    assert "127.0.0.1" not in one and "news-photo" not in one
    # no-photo item: no img, no og:image
    two = (out / "noticias/noticia-2/index.html").read_text(encoding="utf-8")
    assert "og:image" not in two and "/assets/noticias/" not in two
    # photo files: exactly the 4 photos, each downloaded once
    assert len(list((out / "assets/noticias").iterdir())) == 4
    assert len(photo_server.photo_gets()) == 4
    rep = json.loads((tmp_path / "site-report.json").read_text())
    assert rep["noticias"] == 5 and rep["noticias_photos"] == {"reused": 0, "downloaded": 4, "failed": 0}


def test_photo_cache_means_no_download(tmp_path, photo_server):
    site = base_site()
    site["noticias"] = [noticia(photo=photo_server.add("n-20261202-1015-01", jpeg()))]
    r1, out1 = run_build(tmp_path, site, "a", ["--photo-origin", photo_server.origin, "--photo-pace", "0"])
    assert r1.returncode == 0 and len(photo_server.photo_gets()) == 1
    r2, out2 = run_build(tmp_path, site, "b", ["--photo-origin", photo_server.origin, "--photo-pace", "0",
                                                 "--photo-cache", str(out1 / "assets/noticias")])
    assert r2.returncode == 0, r2.stderr
    assert len(photo_server.photo_gets()) == 1  # reused, not fetched again
    assert tree(out1) == tree(out2)
    assert json.loads((tmp_path / "b-report.json").read_text())["noticias_photos"]["reused"] == 1


def test_photo_downloads_are_paced(tmp_path, photo_server):
    site = base_site()
    site["noticias"] = [noticia(nid=f"n-20261202-1015-0{i}", slug=f"n{i}", photo=photo_server.add(
        f"n-20261202-1015-0{i}", jpeg(color=(i, i, i)))) for i in range(3)]
    r, _ = run_build(tmp_path, site, extra=["--photo-origin", photo_server.origin, "--photo-pace", "0.6"])
    assert r.returncode == 0, r.stderr
    t = [ts for ts, p in photo_server.log if p.startswith("/public/news-photo/")]
    assert len(t) == 3 and all(b - a >= 0.55 for a, b in zip(t, t[1:]))


@pytest.mark.parametrize("case", ["exif", "hash", "notjpeg", "404", "toobig"])
def test_bad_photo_is_left_out_but_the_noticia_is_published(tmp_path, photo_server, case):
    nid = "n-20261202-1015-01"
    good = jpeg()
    body = {"exif": jpeg(exif=True), "hash": good, "notjpeg": b"\x89PNG\r\n\x1a\n" + b"0" * 100,
            "404": good, "toobig": b"\xff\xd8\xff\xe0" + b"\0" * (5 * 1024 * 1024)}[case]
    ph = photo_server.add(nid, body)
    if case == "hash":
        ph["url"] = ph["url"][:-16] + "0" * 16
    if case == "404":
        photo_server.photos.pop(nid)
    site = base_site()
    site["noticias"] = [noticia(photo=ph)]
    r, out = run_build(tmp_path, site, extra=["--photo-origin", photo_server.origin, "--photo-pace", "0"])
    assert r.returncode == 0, r.stderr
    assert (out / "noticias/nuevo-disco-de-prueba/index.html").is_file()
    assert not (out / "assets/noticias").exists()
    assert "published without" in r.stderr
    assert sg.check(out) == []


def test_photo_url_from_another_origin_or_id_skips_the_noticia(tmp_path, photo_server):
    ph = photo_server.add("n-20261202-1015-01", jpeg())
    site = base_site()
    site["noticias"] = [noticia(photo={**ph, "url": ph["url"].replace("n-20261202-1015-01", "n-20261202-1015-02")}),
                        noticia(nid="n-20261202-1015-03", slug="otra", photo={**ph, "url": "https://evil.example/p.jpg"})]
    r, out = run_build(tmp_path, site, extra=["--photo-origin", photo_server.origin, "--photo-pace", "0"])
    assert r.returncode == 0
    assert not (out / "noticias").exists() and photo_server.photo_gets() == []


def test_default_photo_origin_is_the_site_feed_origin():
    ph = {"url": "https://qa.sacristia.lacapillaoscura.es/public/news-photo/n-20261202-1015-01?h=0123456789abcdef",
          "w": 1080, "h": 1350, "alt": ""}
    ok = nx.parse_noticias([noticia(photo=ph)], "t", "https://qa.sacristia.lacapillaoscura.es")
    assert ok and ok[0]["photo"]["hash"] == "0123456789abcdef"
    assert nx.parse_noticias([noticia(photo=ph)], "t", "https://sacristia.lacapillaoscura.es") == []


def test_max_50_noticias():
    raw = [noticia(nid=f"n-20261202-{i // 60:02d}{i % 60:02d}-01", slug=f"n-{i}") for i in range(60)]
    assert len(nx.parse_noticias(raw, "t", "https://x")) == 50


# ------------------------------------------------------------------ 4. textos override
def test_textos_from_feed_override_the_file_and_show(tmp_path):
    site = base_site()
    site["textos"] = {"sobre.quien": "Soy Vincent.\n\nVoy a conciertos desde **1999**.",
                      "saber.velas_significado": "Una vela: no vuelvo.",
                      "saber.guias": "- Llega pronto\n- Lleva tapones"}
    r, out = run_build(tmp_path, site)
    assert r.returncode == 0, r.stderr
    sobre = (out / "sobre/index.html").read_text(encoding="utf-8")
    assert "Quién está detrás" in sobre and '<div class="rt"><p>Soy Vincent.</p><p>Voy a conciertos desde <strong>1999</strong>.</p></div>' in sobre
    saber = (out / "saber/index.html").read_text(encoding="utf-8")
    assert '<p class="note">Una vela: no vuelvo.</p>' in saber
    assert "Guías y escena de Madrid" in saber and '<li>Lleva tapones</li>' in saber
    assert "[tu texto" not in saber
    assert (out / "assets/feed.css").is_file() and "/assets/feed.css" in sobre
    assert not (out / "noticias").exists() and "/noticias/" not in (out / "index.html").read_text(encoding="utf-8")
    tienda = (out / "tienda/index.html").read_text(encoding="utf-8")
    assert "Mientras tanto" in tienda  # not in the feed: still hidden
    assert sg.check(out) == []


def test_empty_texto_stays_hidden_and_preview_still_shows_hints(tmp_path):
    site = base_site()
    site["textos"] = {"sobre.quien": "   "}
    r, out = run_build(tmp_path, site)
    assert r.returncode == 0
    assert "Contacto" in (out / "sobre/index.html").read_text(encoding="utf-8")
    site["textos"] = {"saber.velas_significado": "Mi texto."}
    r, out = run_build(tmp_path, site, "pv", ["--preview"])
    assert r.returncode == 0, r.stderr
    saber = (out / "saber/index.html").read_text(encoding="utf-8")
    assert "Mi texto." in saber and "[tu texto: por qué haces los deberes" in saber


def test_bad_texto_is_ignored(tmp_path):
    site = base_site()
    site["textos"] = {"sobre.quien": "Escríbeme a yo@gmail.com", "saber.guias": "x" * 2001,
                      "saber.velas_significado": "Culto a la música"}
    r, out = run_build(tmp_path, site)
    assert r.returncode == 0
    assert len(re.findall(r"texto [a-z._0-9]+ ignored", r.stderr)) == 3
    assert "Contacto" in (out / "sobre/index.html").read_text(encoding="utf-8")
    assert sg.check(out) == []


# ------------------------------------------------------------------ 5. mini-format = the SPA's renderer
@pytest.mark.parametrize("src,html", [
    ("hola", "<p>hola</p>"),
    ("<script>alert(1)</script>", "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"),
    ("a\nb", "<p>a<br>b</p>"),
    ("**negrita** y **otra**", "<p><strong>negrita</strong> y <strong>otra</strong></p>"),
    ("**a https://x.es/b.** c", '<p><strong>a <a class="rt-a" href="https://x.es/b" rel="noopener noreferrer external" '
     'target="_blank">https://x.es/b<span class="sr"> (abre en otra pestaña)</span></a>.</strong> c</p>'),
    ("(ver https://x.es/a_(b))", '<p>(ver <a class="rt-a" href="https://x.es/a_(b)" rel="noopener noreferrer external" '
     'target="_blank">https://x.es/a_(b)<span class="sr"> (abre en otra pestaña)</span></a>)</p>'),
    ("http://x.es no enlaza", "<p>http://x.es no enlaza</p>"),
    ('https://x.es/"onmouseover=1', '<p><a class="rt-a" href="https://x.es/" rel="noopener noreferrer external" '
     'target="_blank">https://x.es/<span class="sr"> (abre en otra pestaña)</span></a>&#34;onmouseover=1</p>'),
    ("p1\n\n\np2", '<div class="rt"><p>p1</p><p>p2</p></div>'),
    # same split as bitacora.js (/\n[ \t]*\n+/): a blank-looking line after the break stays a line of the paragraph
    ("p1\n\n\n  \np2", '<div class="rt"><p>p1</p><p>  <br>p2</p></div>'),
    ("intro\n- a\n- **b**\nfin", '<div class="rt"><p>intro</p><ul class="rt-ul"><li>a</li><li><strong>b</strong></li>'
     '</ul><p>fin</p></div>'),
    ("", ""),
])
def test_mini_format(src, html):
    assert str(nx.rich(src)) == html


def test_mini_format_keeps_the_old_single_paragraph_markup():
    assert str(nx.rich("Texto", "note")) == '<p class="note">Texto</p>'
    assert str(nx.rich("Texto", "")) == '<p class="">Texto</p>'
    assert str(nx.rich("a\n\nb", "note")) == '<div class="rt note"><p>a</p><p>b</p></div>'


def test_plain_excerpt():
    assert nx.plain("**Hola**\n- uno\n- dos", 100) == "Hola · uno · dos"
    assert nx.plain("x" * 200, 10) == "x" * 9 + "…"


# ------------------------------------------------------------------ 6. site_guard noticias rules
def _built_with_news(tmp_path, photo_server):
    site = base_site()
    site["noticias"] = [noticia(photo=photo_server.add("n-20261202-1015-01", jpeg()))]
    r, out = run_build(tmp_path, site, extra=["--photo-origin", photo_server.origin, "--photo-pace", "0"])
    assert r.returncode == 0 and sg.check(out) == []
    return out


def test_guard_refuses_external_img_sacristia_and_foreign_email(tmp_path, photo_server):
    out = _built_with_news(tmp_path, photo_server)
    p = out / "noticias/nuevo-disco-de-prueba/index.html"
    good = p.read_text(encoding="utf-8")
    for bad, why in [('<img src="https://cdn.example/x.jpg" alt="">', "not local"),
                     ('<img src="/assets/noticias/nope.jpg" alt="">', "file missing"),
                     ("https://sacristia.lacapillaoscura.es/public/news-photo/x", "sacristia"),
                     ("yo@gmail.com", "e-mail")]:
        p.write_text(good.replace("</main>", bad + "</main>"), encoding="utf-8")
        assert any(why in e for e in sg.check(out)), bad
    p.write_text(good, encoding="utf-8")
    assert sg.check(out) == []


def test_guard_refuses_bad_or_unused_photo_and_broken_section(tmp_path, photo_server):
    out = _built_with_news(tmp_path, photo_server)
    f = next((out / "assets/noticias").iterdir())
    good = f.read_bytes()
    f.write_bytes(jpeg(exif=True))
    assert any("EXIF" in e for e in sg.check(out))
    f.write_bytes(good)
    (out / "assets/noticias/n-20261202-1015-09-0123456789abcdef.jpg").write_bytes(good)
    assert any("not used" in e for e in sg.check(out))
    (out / "assets/noticias/n-20261202-1015-09-0123456789abcdef.jpg").unlink()
    (out / "noticias/huerfana").mkdir()
    (out / "noticias/huerfana/index.html").write_text("<p>x</p>", encoding="utf-8")
    assert any("not listed" in e for e in sg.check(out))


def test_guard_cli_exit_codes(tmp_path):
    r, out = run_build(tmp_path, base_site())
    ok = subprocess.run([sys.executable, "-B", str(BUILD / "site_guard.py"), str(out), str(REPO)], capture_output=True)
    assert ok.returncode == 0
    (out / "index.html").write_text((out / "index.html").read_text(encoding="utf-8") + '<a href="/noticias/">x</a>',
                                    encoding="utf-8")
    bad = subprocess.run([sys.executable, "-B", str(BUILD / "site_guard.py"), str(out)], capture_output=True)
    assert bad.returncode == 5


# ------------------------------------------------------------------ 7. workflow + rebuild.sh (static checks)
def test_workflow_cron_and_pages_build_only_after_own_commit():
    wf = (REPO / ".github/workflows/build-pages.yml").read_text(encoding="utf-8")
    assert re.search(r'cron: "3,23,43 \* \* \* \*"', wf)
    assert '"23 */2 * * *"' not in wf
    publish = wf[wf.index("- name: Publish"):wf.index("- name: Configure Pages")]
    assert 'elif [ "$CHANGED" = true ] || [ "$FORCE" = true ]; then' in publish
    assert "EVENT" not in publish and "push ]" not in publish


def test_rebuild_passes_the_published_photos_as_cache():
    sh = (BUILD / "rebuild.sh").read_text(encoding="utf-8")
    assert "[ -d assets/noticias ] && PHOTOS=(--photo-cache assets/noticias)" in sh
    assert '${PHOTOS[@]+"${PHOTOS[@]}"}' in sh


# ------------------------------------------------------------------ 8. rebuild.sh end to end (branch mode, no push)
def _git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=cwd,
                          capture_output=True, text=True, check=True).stdout


def test_rebuild_sh_branch_mode_commits_news_once_and_reuses_photos(tmp_path, photo_server):
    import shutil
    repo = tmp_path / "repo"
    shutil.copytree(REPO, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "published site")
    site = base_site()
    site["noticias"] = [noticia(photo=photo_server.add("n-20261202-1015-01", jpeg()))]
    site["textos"] = {"sobre.quien": "Soy yo."}
    sf = tmp_path / "site.json"
    sf.write_text(json.dumps(site, ensure_ascii=False), encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(tmp_path), "PY": sys.executable,
           "MODE": "branch", "PUSH": "0", "WORK": str(tmp_path / "work"), "SOURCE_FILE": str(FIX / "agenda.json"),
           "SITE_FILE": str(sf), "GITHUB_OUTPUT": str(tmp_path / "gh-out"),
           "BUILD_ARGS": f"--today 2026-12-01 --photo-origin {photo_server.origin} --photo-pace 0",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org"}
    r = subprocess.run(["bash", "build/rebuild.sh"], cwd=repo, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "changed=true" in (tmp_path / "gh-out").read_text()
    files = _git(repo, "show", "--name-only", "--format=", "HEAD").split()
    assert "noticias/nuevo-disco-de-prueba/index.html" in files and "assets/feed.css" in files
    assert any(f.startswith("assets/noticias/n-20261202-1015-01-") for f in files)
    assert len(photo_server.photo_gets()) == 1
    # second run: same feed -> photo reused from the published copy, nothing changes, no commit
    (tmp_path / "gh-out").write_text("")
    head = _git(repo, "rev-parse", "HEAD")
    r = subprocess.run(["bash", "build/rebuild.sh"], cwd=repo, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "changed=false" in (tmp_path / "gh-out").read_text()
    assert _git(repo, "rev-parse", "HEAD") == head and len(photo_server.photo_gets()) == 1
    # the noticia is withdrawn ("Quitar de la web"): its page and photo leave the site in the next commit
    site["noticias"] = []
    sf.write_text(json.dumps(site, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(["bash", "build/rebuild.sh"], cwd=repo, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (repo / "noticias").exists() and not (repo / "assets/noticias").exists()
    assert "/noticias/" not in (repo / "index.html").read_text(encoding="utf-8")
