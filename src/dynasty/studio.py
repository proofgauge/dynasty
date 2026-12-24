"""Local dark-mode studio server."""

from __future__ import annotations

import io
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dynasty.config import RenderConfig
from dynasty.models import DocumentError, list_presets, load_document
from dynasty.render import render_frame
from dynasty.themes import list_themes

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _read_studio_html() -> bytes:
    path = STATIC_DIR / "studio.html"
    return path.read_bytes()


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "dynasty-studio/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            self._send(200, _read_studio_html(), "text/html; charset=utf-8")
            return
        if path == "/api/meta":
            payload = {
                "presets": list_presets(),
                "themes": list_themes(),
                "modes": ["tree", "timeline", "split"],
                "aspects": ["16:9", "9:16"],
            }
            self._send(200, json.dumps(payload).encode("utf-8"), "application/json")
            return
        self._send(404, b'{"error":"not found"}', "application/json")

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, b'{"error":"invalid json"}', "application/json")
            return
        if path == "/api/cli":
            cfg = _config_from_payload(data)
            body = json.dumps({"command": cfg.to_cli()}).encode("utf-8")
            self._send(200, body, "application/json")
            return
        if path != "/api/preview":
            self._send(404, b'{"error":"not found"}', "application/json")
            return
        try:
            cfg = _config_from_payload(data)
            doc = load_document(preset=cfg.preset, file=cfg.file)
            year = data.get("year")
            if year is None:
                year = doc.end_year
            year = float(year)
            width, height = cfg.frame_size()
            # Studio preview uses a lighter raster for responsiveness.
            preview_w = 960 if cfg.aspect == "16:9" else 540
            preview_h = int(preview_w * height / width)
            image = render_frame(doc, cfg, year=year, size=(preview_w, preview_h))
            buf = io.BytesIO()
            image.save(buf, format="PNG", optimize=True)
            self._send(200, buf.getvalue(), "image/png")
        except (DocumentError, ValueError, KeyError) as exc:
            body = json.dumps({"error": str(exc)}).encode("utf-8")
            self._send(400, body, "application/json")


def _config_from_payload(data: dict[str, Any]) -> RenderConfig:
    cfg = RenderConfig(
        preset=data.get("preset") or "julio-claudian",
        file=data.get("file"),
        mode=data.get("mode") or "split",
        theme=data.get("theme") or "dark-doc",
        aspect=data.get("aspect") or "16:9",
        fps=int(data.get("fps") or 24),
        duration=float(data.get("duration") or 12),
        font_scale=float(data.get("font_scale") or data.get("fontScale") or 1.0),
        grain=float(data.get("grain") if data.get("grain") is not None else 0.10),
        output=data.get("output") or "dynasty.mp4",
    )
    cfg.validate()
    return cfg


def make_server(host: str = "127.0.0.1", port: int = 8771) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), StudioHandler)


def serve(
    host: str = "127.0.0.1",
    port: int = 8771,
    *,
    open_browser: bool = True,
) -> None:
    httpd = make_server(host, port)
    actual_port = httpd.server_address[1]
    url = f"http://{host}:{actual_port}/"
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    print(f"dynasty studio  {url}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
