from pathlib import Path

from dynasty.config import RenderConfig
from dynasty.export import export_gif, export_mp4, write_srt
from dynasty.models import load_preset


def _short_cfg(output: Path, **kwargs) -> RenderConfig:
    data = dict(
        preset="tudors",
        mode="timeline",
        theme="dark-doc",
        aspect="16:9",
        fps=4,
        duration=0.75,
        grain=0.0,
        width=320,
        height=180,
        output=str(output),
        export_srt=True,
    )
    data.update(kwargs)
    cfg = RenderConfig(**data)
    cfg.validate()
    return cfg


def test_mp4_export_h264(tmp_path: Path):
    doc = load_preset("tudors")
    out = tmp_path / "clip.mp4"
    cfg = _short_cfg(out, audio="synth")
    path = export_mp4(doc, cfg, out)
    assert path.is_file()
    assert path.stat().st_size > 1000
    srt = out.with_suffix(".srt")
    assert srt.is_file()
    text = srt.read_text(encoding="utf-8")
    assert "-->" in text
    assert "Elizabeth" in text or "Henry" in text or "Bosworth" in text


def test_gif_export_palette(tmp_path: Path):
    doc = load_preset("julio-claudian")
    out = tmp_path / "clip.gif"
    cfg = _short_cfg(out, preset="julio-claudian", mode="tree")
    path = export_gif(doc, cfg, out)
    assert path.is_file()
    header = path.read_bytes()[:6]
    assert header in {b"GIF87a", b"GIF89a"}


def test_srt_writer(tmp_path: Path):
    doc = load_preset("tokugawa")
    cfg = RenderConfig(duration=8, export_srt=True)
    path = write_srt(doc, cfg, tmp_path / "tokugawa.srt")
    body = path.read_text(encoding="utf-8")
    assert "Ieyasu" in body or "shogun" in body
