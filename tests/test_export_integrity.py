"""Export checks with one fictional person and no audio track."""

import json
from pathlib import Path

import pytest
from PIL import Image

from dynasty import export, html_preview
from dynasty.cli import main
from dynasty.config import RenderConfig
from dynasty.models import load_path, parse_document
from dynasty.render import _caption, year_at


def family():
    return {
        "title": "Fiction",
        "people": [{"id": "a", "name": "A", "born": 2, "died": 9}],
        "events": [{"year": 10, "title": "End"}],
        "start_year": 0,
        "end_year": 10,
    }


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "family.json"
    src.write_text(json.dumps(family()), encoding="utf-8")
    return src


def unexpected(*args, **kwargs):
    pytest.fail("Refuse conflicting paths before rendering")


@pytest.mark.parametrize("command", ["preview-html", "poster"])
@pytest.mark.parametrize("first", [True, False])
def test_protect_source_before_and_after_subcommand(source, command, first, monkeypatch):
    monkeypatch.setattr(html_preview, "build_preview_html", unexpected)
    monkeypatch.setattr(export, "render_frame", unexpected)
    original = source.read_bytes()
    flags = ["--file", str(source)]
    args = [*flags, command] if first else [command, *flags]
    assert main([*args, "-o", str(source)]) == 2
    assert source.read_bytes() == original


@pytest.mark.parametrize("flag", ["--config", "--audio", "--file"])
def test_subtitle_cannot_alias_an_input(source, flag, monkeypatch):
    monkeypatch.setattr(export, "ffmpeg_bin", unexpected)
    path = source
    args = ["--file", str(source)]
    if flag != "--file":
        path = source.with_name("config.json" if flag == "--config" else "silent.wav")
        path.write_bytes(b"{}" if flag == "--config" else b"input")
        args += [flag, str(path)]
    original = path.read_bytes()
    movie = source.with_name("movie.mp4")
    captions = movie.with_suffix(".srt")
    captions.hardlink_to(path)
    assert main([*args, "--export-srt", "-o", str(movie)]) == 2
    assert captions.samefile(path) and path.read_bytes() == original
    assert not movie.exists()


def test_python_api_remembers_loaded_document(source, monkeypatch):
    monkeypatch.chdir(source.parent)
    doc = load_path(source.name)
    monkeypatch.chdir(source.parent.parent)
    cfg = RenderConfig()
    original = source.read_bytes()
    for write in (export.write_svg, export.write_srt, html_preview.write_preview_html):
        with pytest.raises(ValueError, match="separate"):
            write(doc, cfg, source)
    assert source.read_bytes() == original
    assert "source_path" not in doc.to_dict()


def test_preview_short_write_preserves_existing_html(source, monkeypatch):
    html = source.with_name("view.html")
    html.write_bytes(b"approved")
    write = Path.write_text

    def partial(path, value, **kwargs):
        return write(path, value[:20], **kwargs)

    monkeypatch.setattr(Path, "write_text", partial)
    assert main(["preview-html", "--file", str(source), "-o", str(html)]) == 2
    assert html.read_bytes() == b"approved"


def test_poster_and_captions_stay_together(source, monkeypatch):
    out = source.with_name("still.png")
    srt = out.with_suffix(".srt")
    out.write_bytes(b"image")
    srt.write_bytes(b"captions")
    monkeypatch.setattr(export, "render_frame", lambda *a, **kw: Image.new("RGB", (64, 36)))

    def interrupt(doc, cfg, path):
        path.write_bytes(b"partial")
        raise OSError("disk full")

    args = ["--file", str(source), "--export-srt", "-o", str(out)]
    with monkeypatch.context() as patch:
        patch.setattr(export, "write_srt", interrupt)
        assert main(args) == 2
    assert out.read_bytes() == b"image" and srt.read_bytes() == b"captions"
    assert set(source.parent.iterdir()) == {source, out, srt}
    assert main(args) == 0
    with Image.open(out) as image:
        image.verify()
    assert "End" in srt.read_text(encoding="utf-8")


def test_failed_extensionless_export_does_not_rewrite_config(source, monkeypatch):
    def unavailable():
        raise export.ExportError("no encoder")

    monkeypatch.setattr(export, "ffmpeg_bin", unavailable)
    output = str(source.with_name("movie"))
    cfg = RenderConfig(output=output)
    with pytest.raises(export.ExportError):
        export.export_animation(load_path(source), cfg)
    assert cfg.output == output


def test_zero_is_a_bound_and_not_an_era_alias():
    data = family()
    data["era"] = "bce"
    doc = parse_document(data)
    assert doc.start_year == 0
    assert [doc.format_year(v) for v in (-1, 0, 1)] == ["1 BC", "0", "AD 1"]
    data["start_year"], data["end_year"] = -10, 0
    assert parse_document(data).end_year == 0
    data.pop("end_year")
    data["people"][0]["died"] = 0
    assert parse_document(data).end_year == 0


def test_eased_first_frame_timing_and_simultaneous_events(tmp_path):
    data = family()
    data["end_year"] = 100
    data["events"] = [
        {"year": y, "title": f"Event {y}"} for y in [100, 10, 9, 101, -2]
    ]
    doc = parse_document(data)
    cfg = RenderConfig(fps=10, duration=1.1)
    assert year_at(doc, 0.1) < 9 < 10 < year_at(doc, 0.2)
    assert _caption(doc, 9.9) == "Event 9"
    assert _caption(doc, year_at(doc, 0.2)) == "Event 10"
    out = export.write_srt(doc, cfg, tmp_path / "events.srt")
    text = out.read_text(encoding="utf-8")
    assert text.count("-->") == 2
    assert "00:00:00,200 --> 00:00:01,000" in text
    assert "00:00:01,000 --> 00:00:01,100" in text
    assert "Event 9" in text and "Event 10" in text and "Event 100" in text
    assert "Event 101" not in text and "Event -2" not in text


@pytest.mark.parametrize("count", [1, 3])
def test_short_clips_have_no_cues_after_playback(count, tmp_path):
    cfg = RenderConfig(fps=4, duration=count / 4)
    out = export.write_srt(parse_document(family()), cfg, tmp_path / "small.srt")
    text = out.read_text(encoding="utf-8")
    if count == 1:
        assert "00:00:00,000 --> 00:00:00,250" in text
        assert "Fiction" in text
    else:
        assert "00:00:00,500 --> 00:00:00,750" in text
        assert "End" in text


def test_explicit_year_zero_reaches_svg_and_jpeg(source, monkeypatch):
    seen = []

    def fake_svg(doc, cfg, year):
        seen.append(year)
        return "<svg/>"

    def fake_frame(doc, cfg, year):
        seen.append(year)
        return Image.new("RGB", (32, 18))

    monkeypatch.setattr(export, "render_svg", fake_svg)
    monkeypatch.setattr(export, "render_frame", fake_frame)
    for extension in ("svg", "jpeg"):
        out = source.with_name(f"poster.{extension}")
        assert main(["poster", "--file", str(source), "--year", "0", "-o", str(out)]) == 0
    assert seen == [0, 0]
    with Image.open(source.with_name("poster.jpeg")) as image:
        assert image.format == "JPEG"


def test_invalid_duration_never_starts_encoder_or_changes_movie(source, monkeypatch):
    monkeypatch.setattr(export, "ffmpeg_bin", unexpected)
    target = source.with_name("clip.mp4")
    target.write_bytes(b"approved")
    with pytest.raises(ValueError, match="duration"):
        export.export_mp4(load_path(source), RenderConfig(duration=float("nan")), target)
    assert target.read_bytes() == b"approved"
