"""Shared helpers for the builder tests (pytest; run from the repo root: python -m pytest build/tests).
fixtures/agenda.json + fixtures/site.json = La Sacristía's PUBLIC prod feeds of 1 Dec 2026 (no noticias/textos keys)."""
import hashlib
import io
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

BUILD = Path(__file__).resolve().parents[1]
REPO = BUILD.parent
FIX = Path(__file__).resolve().parent / "fixtures"
TODAY = "2026-12-01"
sys.path.insert(0, str(BUILD))


def jpeg(w=1080, h=1350, color=(40, 30, 30), exif=False, quality=86):
    from PIL import Image
    im = Image.new("RGB", (w, h), color)
    buf = io.BytesIO()
    kw = {}
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "PhoneMaker"  # Make
        ex[0x8825] = {1: "N", 2: (40.0, 25.0, 0.0)}  # GPS IFD
        kw["exif"] = ex.tobytes()
    im.save(buf, "JPEG", quality=quality, **kw)
    return buf.getvalue()


def h16(b):
    return hashlib.sha256(b).hexdigest()[:16]


class PhotoServer:
    """Fake La Sacristía /public/news-photo/<id>?h= (302 -> /s3/<id>.jpg like the presigned S3 GET)."""

    def __init__(self):
        self.photos, self.log = {}, []
        srv = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                srv.log.append((time.monotonic(), self.path))
                path = self.path.split("?")[0]
                if path.startswith("/public/news-photo/"):
                    nid = path.rsplit("/", 1)[1]
                    if nid not in srv.photos:
                        self.send_response(404)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(b'{"ok":false,"error":"no photo","code":"not_found"}')
                        return
                    self.send_response(302)
                    self.send_header("Location", f"/s3/{nid}.jpg?X-Amz-Signature=abc")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                if path.startswith("/s3/"):
                    nid = path[4:-4]
                    body = srv.photos.get(nid)
                    if body is None:
                        self.send_response(403)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.origin = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.t.start()

    def add(self, nid, body):
        self.photos[nid] = body
        return {"url": f"{self.origin}/public/news-photo/{nid}?h={h16(body)}", "w": 1080, "h": 1350,
                "alt": "Portada del disco sobre una mesa"}

    def photo_gets(self):
        return [p for _, p in self.log if p.startswith("/public/news-photo/")]

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def photo_server():
    s = PhotoServer()
    yield s
    s.close()


def base_site():
    return json.loads((FIX / "site.json").read_text(encoding="utf-8"))


def noticia(nid="n-20261202-1015-01", slug="nuevo-disco-de-prueba", title="Nuevo disco de prueba", date="2026-12-02",
            body="Primer párrafo con **negrita**.\n\n- uno\n- dos\n\nMás en https://example.org/disco.", photo=None,
            link=None, event=None):
    return {"id": nid, "slug": slug, "title": title, "date": date, "body": body, "photo": photo, "link": link,
            "event": event}


def run_build(tmp_path, site, out_name="site", extra=(), agenda=None):
    """Runs build.py (as rebuild.sh does) on a site feed dict; returns (CompletedProcess, out dir)."""
    sf = tmp_path / f"{out_name}-site.json"
    sf.write_text(json.dumps(site, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / out_name
    cmd = [sys.executable, "-B", str(BUILD / "build.py"), "--source-file", str(agenda or FIX / "agenda.json"),
           "--site-file", str(sf), "--out", str(out), "--today", TODAY, "--og-keep", str(REPO / "assets/og-semana.jpg"),
           "--report", str(tmp_path / f"{out_name}-report.json"), *extra]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO))
    return r, out


def tree(d):
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(Path(d).rglob("*")) if p.is_file()}
