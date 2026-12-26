"""Video, GIF, still, subtitle, and audio export."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from dynasty._output import staged_output
from dynasty.config import RenderConfig
from dynasty.models import DynastyDoc
from dynasty.render import render_frame, render_poster
from dynasty.svg import render_svg


class ExportError(RuntimeError):
    """Raised when FFmpeg or export fails."""


def ffmpeg_bin() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise ExportError("ffmpeg is required for MP4 and GIF export")
    return path


def write_png(image: Image.Image, path: str | Path) -> Path:
    final = Path(path)
    with staged_output(final) as out:
        image.save(out, format="PNG", optimize=True)
        return final


def write_svg(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    final = Path(path)
    with staged_output(final) as out:
        out.write_text(render_svg(doc, cfg), encoding="utf-8")
        return final


def write_srt(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cues: list[tuple[float, float, str]] = []
    events = sorted(doc.events, key=lambda e: e.year)
    if not events:
        events_years = [(doc.start_year, doc.title)]
    else:
        events_years = [(e.year, e.title) for e in events]
    span = max(1, doc.end_year - doc.start_year)
    for i, (year, title) in enumerate(events_years):
        start_p = (year - doc.start_year) / span
        if i + 1 < len(events_years):
            end_year = events_years[i + 1][0]
        else:
            end_year = doc.end_year
        end_p = (end_year - doc.start_year) / span
        t0 = max(0.0, start_p) * cfg.duration
        t1 = max(t0 + 0.4, min(cfg.duration, end_p * cfg.duration))
        suc = doc.active_succession(year)
        extra = ""
        if suc:
            person = doc.person_map().get(suc.ruler)
            if person:
                extra = f" — {person.name}"
        cues.append((t0, t1, f"{doc.format_year(year)}  {title}{extra}"))

    def stamp(seconds: float) -> str:
        ms = int(round(seconds * 1000))
        h, rem = divmod(ms, 3_600_000)
        m, rem = divmod(rem, 60_000)
        s, milli = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"

    lines: list[str] = []
    for i, (t0, t1, text) in enumerate(cues, start=1):
        lines += [str(i), f"{stamp(t0)} --> {stamp(t1)}", text, ""]
    with staged_output(out, allow_empty=True) as stage:
        stage.write_text("\n".join(lines), encoding="utf-8")
    return out


def synthesize_bed(path: Path, duration: float, sample_rate: int = 44100) -> Path:
    n = int(duration * sample_rate)
    t = np.arange(n) / sample_rate
    drone = 0.08 * np.sin(2 * np.pi * 110 * t)
    fifth = 0.04 * np.sin(2 * np.pi * 165 * t)
    shimmer = 0.015 * np.sin(2 * np.pi * 220 * t + 0.4 * np.sin(2 * np.pi * 0.07 * t))
    env = np.minimum(1.0, t / 0.8) * np.minimum(1.0, (duration - t) / 0.8)
    audio = np.clip((drone + fifth + shimmer) * env, -1, 1)
    pcm = (audio * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return path


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ExportError(proc.stderr.strip() or "ffmpeg failed")


def iter_frames(doc: DynastyDoc, cfg: RenderConfig):
    total = max(1, int(round(cfg.duration * cfg.fps)))
    size = cfg.frame_size()
    for i in range(total):
        progress = 0.0 if total == 1 else i / (total - 1)
        yield render_frame(doc, cfg, progress=progress, size=size)


def export_mp4(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    final = Path(path)
    with staged_output(final) as out:
        ffmpeg = ffmpeg_bin()
        width, height = cfg.frame_size()
        with tempfile.TemporaryDirectory(prefix="dynasty-") as tmp:
            tmp_path = Path(tmp)
            audio_path: Path | None = None
            if cfg.audio:
                if cfg.audio in {"synth", "bed", "1", "true"}:
                    audio_path = synthesize_bed(tmp_path / "bed.wav", cfg.duration)
                else:
                    src = Path(cfg.audio)
                    if not src.is_file():
                        raise ExportError(f"audio file not found: {src}")
                    audio_path = src
            cmd = [
                ffmpeg,
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                f"{width}x{height}",
                "-r",
                str(cfg.fps),
                "-i",
                "-",
            ]
            if audio_path:
                cmd += ["-i", str(audio_path), "-shortest"]
            cmd += [
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "18",
                "-preset",
                "medium",
                "-movflags",
                "+faststart",
            ]
            if audio_path:
                cmd += ["-c:a", "aac", "-b:a", "160k"]
            cmd.append(str(out))
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            assert proc.stdin is not None
            try:
                for frame in iter_frames(doc, cfg):
                    proc.stdin.write(frame.convert("RGB").tobytes())
            finally:
                proc.stdin.close()
            stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            code = proc.wait()
            if code != 0:
                raise ExportError(stderr.strip() or "ffmpeg mp4 export failed")
        if cfg.export_srt:
            write_srt(doc, cfg, out.with_suffix(".srt"))
        return final


def export_gif(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    final = Path(path)
    with staged_output(final) as out:
        ffmpeg = ffmpeg_bin()
        width, height = cfg.frame_size()
        with tempfile.TemporaryDirectory(prefix="dynasty-gif-") as tmp:
            tmp_path = Path(tmp)
            palette = tmp_path / "palette.png"
            raw_pattern = tmp_path / "frame-%04d.png"
            for i, frame in enumerate(iter_frames(doc, cfg)):
                frame.save(tmp_path / f"frame-{i:04d}.png")
            _run(
                [
                    ffmpeg,
                    "-y",
                    "-framerate",
                    str(cfg.fps),
                    "-i",
                    str(raw_pattern),
                    "-vf",
                    "palettegen=stats_mode=diff",
                    str(palette),
                ]
            )
            _run(
                [
                    ffmpeg,
                    "-y",
                    "-framerate",
                    str(cfg.fps),
                    "-i",
                    str(raw_pattern),
                    "-i",
                    str(palette),
                    "-lavfi",
                    "paletteuse=dither=bayer:bayer_scale=5",
                    str(out),
                ]
            )
            _ = (width, height)
        if cfg.export_srt:
            write_srt(doc, cfg, out.with_suffix(".srt"))
        return final


def export_animation(doc: DynastyDoc, cfg: RenderConfig) -> Path:
    output = Path(cfg.output)
    suffix = output.suffix.lower()
    if suffix == ".gif":
        return export_gif(doc, cfg, output)
    if suffix in {".png", ".jpg", ".jpeg"}:
        return write_png(render_poster(doc, cfg), output)
    if suffix == ".svg":
        return write_svg(doc, cfg, output)
    if suffix in {".mp4", ".m4v", ""}:
        if suffix == "":
            output = output.with_suffix(".mp4")
            cfg.output = str(output)
        return export_mp4(doc, cfg, output)
    raise ExportError(f"unsupported output format: {suffix}")


def export_still(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    out = Path(path)
    if out.suffix.lower() == ".svg":
        return write_svg(doc, cfg, out)
    year = cfg.year if cfg.year is not None else float(doc.end_year)
    image = render_frame(doc, cfg, year=year)
    return write_png(image, out)
