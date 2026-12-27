"""Video, GIF, still, subtitle, and audio export."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from dynasty._encoder import frame_pipe
from dynasty._output import source_paths, staged_output
from dynasty.config import RenderConfig
from dynasty.models import DynastyDoc
from dynasty.render import render_frame, year_at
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
    source = getattr(image, "filename", None)
    with staged_output(final, inputs=(Path(source),) if source else ()) as out:
        image.save(out, format="PNG", optimize=True)
        return final


def write_svg(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    final = Path(path)
    with staged_output(final, inputs=source_paths(doc, cfg)) as out:
        svg = render_svg(doc, cfg, year=cfg.year)
        if out.write_text(svg, encoding="utf-8") != len(svg):
            raise OSError("Incomplete SVG export")
        return final


def _event_frame(doc: DynastyDoc, year: int, count: int) -> int:
    """Find the first sampled frame reaching the year on the eased timeline."""
    lo, hi = 0, count
    while lo < hi:
        mid = (lo + hi) // 2
        if year_at(doc, mid / max(1, count - 1)) < year:
            lo = mid + 1
        else:
            hi = mid
    return lo


def write_srt(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    out = Path(path)
    cfg.validate()
    count = _frame_count(cfg)
    people = doc.person_map()
    cues: dict[int, list[str]] = {}
    for event in sorted(doc.events, key=lambda item: item.year):
        if not doc.start_year <= event.year <= doc.end_year:
            continue
        frame = _event_frame(doc, event.year, count)
        if frame == count:
            continue
        succession = doc.active_succession(event.year)
        ruler = people.get(succession.ruler) if succession else None
        extra = f" — {ruler.name}" if ruler else ""
        text = f"{doc.format_year(event.year)}  {event.title}{extra}"
        cues.setdefault(frame, []).append(text)
    if not cues:
        cues[0] = [f"{doc.format_year(doc.start_year)}  {doc.title}"]

    def stamp(frame: int) -> str:
        ms = int(frame * 1000 // cfg.fps)
        h, rem = divmod(ms, 3_600_000)
        m, rem = divmod(rem, 60_000)
        s, milli = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"

    lines: list[str] = []
    starts = list(cues)
    for i, first in enumerate(starts, 1):
        stop = starts[i] if i < len(starts) else count
        lines += [str(i), f"{stamp(first)} --> {stamp(stop)}", *cues[first], ""]
    text = "\n".join(lines)
    with staged_output(out, inputs=source_paths(doc, cfg)) as stage:
        if stage.write_text(text, encoding="utf-8") != len(text):
            raise OSError("Incomplete SRT export")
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


def _frame_count(cfg: RenderConfig) -> int:
    return max(1, int(round(cfg.duration * cfg.fps)))


def iter_frames(doc: DynastyDoc, cfg: RenderConfig):
    total = _frame_count(cfg)
    size = cfg.frame_size()
    for i in range(total):
        progress = 0.0 if total == 1 else i / (total - 1)
        yield render_frame(doc, cfg, progress=progress, size=size)


def export_mp4(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    cfg.validate()
    final = Path(path)
    with staged_output(final, inputs=source_paths(doc, cfg), captions=cfg.export_srt) as out:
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
                cmd += ["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0"]
                cmd += ["-af", "apad", "-shortest"]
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
            with frame_pipe(
                cmd, (width, height), "RGB", _frame_count(cfg), error=ExportError
            ) as send:
                for frame in iter_frames(doc, cfg):
                    send(frame)
        if cfg.export_srt:
            write_srt(doc, cfg, out.with_suffix(".srt"))
        return final


def export_gif(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    cfg.validate()
    final = Path(path)
    with staged_output(final, inputs=source_paths(doc, cfg), captions=cfg.export_srt) as out:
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
    if suffix in {".png", ".jpg", ".jpeg", ".svg"}:
        return export_still(doc, cfg, output)
    if suffix in {".mp4", ".m4v", ""}:
        if suffix == "":
            output = output.with_suffix(".mp4")
        return export_mp4(doc, cfg, output)
    raise ExportError(f"unsupported output format: {suffix}")


def export_still(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    final = Path(path)
    with staged_output(final, inputs=source_paths(doc, cfg), captions=cfg.export_srt) as out:
        if out.suffix.lower() == ".svg":
            write_svg(doc, cfg, out)
        else:
            year = cfg.year if cfg.year is not None else float(doc.end_year)
            image = render_frame(doc, cfg, year=year)
            if out.suffix.lower() in {".jpg", ".jpeg"}:
                image.convert("RGB").save(out, format="JPEG", quality=95)
            else:
                write_png(image, out)
        if cfg.export_srt:
            write_srt(doc, cfg, out.with_suffix(".srt"))
    return final
