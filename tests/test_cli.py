from pathlib import Path

from dynasty.cli import main
from dynasty.config import RenderConfig
from dynasty.html_preview import build_preview_html
from dynasty.models import load_preset


def test_presets_command(capsys):
    assert main(["presets"]) == 0
    out = capsys.readouterr().out
    assert "julio-claudian" in out
    assert "tudors" in out
    assert "tokugawa" in out


def test_preview_html_command(tmp_path: Path):
    out = tmp_path / "preview.html"
    args = ["preview-html", "--preset", "tudors", "--theme", "encyclopedia", "-o", str(out)]
    assert main(args) == 0
    text = out.read_text(encoding="utf-8")
    assert "House of Tudor" in text
    assert "scrub" in text
    assert "cdn." not in text.lower()


def test_poster_png_and_svg(tmp_path: Path):
    png = tmp_path / "poster.png"
    svg = tmp_path / "poster.svg"
    common = ["poster", "--preset", "julio-claudian", "--mode", "tree", "--theme", "parchment"]
    assert main([*common, "--width", "480", "--height", "270", "-o", str(png)]) == 0
    assert png.is_file() and png.stat().st_size > 1000
    assert main([*common, "--format", "svg", "-o", str(svg)]) == 0
    assert "<svg" in svg.read_text(encoding="utf-8")


def test_config_file_and_custom_json(tmp_path: Path):
    doc = load_preset("tokugawa")
    src = tmp_path / "custom.json"
    import json

    src.write_text(json.dumps(doc.to_dict()), encoding="utf-8")
    cfg_path = tmp_path / "render.toml"
    cfg_path.write_text(
        'preset = "tudors"\nmode = "timeline"\ntheme = "royal-velvet"\nduration = 2\nfps = 6\n',
        encoding="utf-8",
    )
    out = tmp_path / "still.png"
    code = main(
        [
            "poster",
            "--config",
            str(cfg_path),
            "--file",
            str(src),
            "--width",
            "480",
            "--height",
            "270",
            "-o",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()


def test_html_builder_self_contained():
    html = build_preview_html(load_preset("tokugawa"), RenderConfig(preset="tokugawa"))
    assert "Tokugawa" in html
    assert "<script>" in html
    assert "http://" not in html
    assert "https://" not in html


def test_unknown_file_returns_error(tmp_path: Path):
    missing = tmp_path / "nope.yaml"
    assert main(["--file", str(missing), "-o", str(tmp_path / "x.png")]) == 2
