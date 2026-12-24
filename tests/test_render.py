from io import BytesIO

from PIL import Image

from dynasty.config import RenderConfig
from dynasty.models import load_preset
from dynasty.render import render_frame, render_poster, year_at
from dynasty.svg import render_svg
from dynasty.themes import list_themes


def _cfg(**kwargs) -> RenderConfig:
    data = dict(mode="split", theme="dark-doc", aspect="16:9", grain=0.05, width=640, height=360)
    data.update(kwargs)
    cfg = RenderConfig(**data)
    cfg.validate()
    return cfg


def test_render_modes_and_themes():
    doc = load_preset("tudors")
    for mode in ("tree", "timeline", "split"):
        image = render_frame(doc, _cfg(mode=mode), year=1558)
        assert image.size == (640, 360)
        assert image.mode == "RGB"
    for theme in list_themes():
        image = render_frame(doc, _cfg(theme=theme), year=1509)
        assert image.size == (640, 360)


def test_portrait_aspect_and_poster():
    doc = load_preset("tokugawa")
    cfg = RenderConfig(
        mode="split", theme="parchment", aspect="9:16", grain=0.0, width=360, height=640
    )
    image = render_poster(doc, cfg)
    assert image.size == (360, 640)
    buf = BytesIO()
    image.save(buf, format="PNG")
    assert buf.tell() > 1000


def test_year_at_endpoints():
    doc = load_preset("julio-claudian")
    assert year_at(doc, 0) == doc.start_year
    assert year_at(doc, 1) == doc.end_year


def test_svg_contains_title_and_nodes():
    doc = load_preset("julio-claudian")
    svg = render_svg(doc, _cfg(mode="tree"))
    assert "<svg" in svg
    assert "Julio-Claudian" in svg
    assert "Augustus" in svg
    assert "circle" in svg


def test_active_ruler_spotlight_changes_pixels():
    doc = load_preset("tudors")
    a = render_frame(doc, _cfg(mode="tree"), year=1500)
    b = render_frame(doc, _cfg(mode="tree"), year=1590)
    assert a.tobytes() != b.tobytes()
    # Ensure the later frame is a real image
    assert isinstance(b, Image.Image)
