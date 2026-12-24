import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dynasty.studio import make_server


def _serve():
    httpd = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    return httpd, f"http://{host}:{port}"


def test_studio_get_root_and_preview():
    httpd, base = _serve()
    try:
        with urlopen(base + "/", timeout=10) as resp:
            html = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "dynasty" in html
            assert "Copy CLI Command" in html
            assert "Year scrubber" in html
        with urlopen(base + "/api/meta", timeout=10) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            assert "tudors" in meta["presets"]
        payload = json.dumps(
            {
                "preset": "tudors",
                "mode": "split",
                "theme": "dark-doc",
                "aspect": "16:9",
                "year": 1558,
                "font_scale": 1.0,
            }
        ).encode("utf-8")
        req = Request(
            base + "/api/preview",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=30) as resp:
            body = resp.read()
            assert resp.status == 200
            assert resp.headers.get_content_type() == "image/png"
            assert body[:8] == b"\x89PNG\r\n\x1a\n"
            assert len(body) > 1000
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_studio_preview_rejects_bad_preset():
    httpd, base = _serve()
    try:
        payload = json.dumps({"preset": "not-a-house", "mode": "tree"}).encode("utf-8")
        req = Request(
            base + "/api/preview",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(req, timeout=10)
            raise AssertionError("expected HTTP 400")
        except HTTPError as exc:
            assert exc.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
