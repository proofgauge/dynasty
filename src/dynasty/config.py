"""Render configuration from CLI flags and config files."""

from __future__ import annotations

import json
import math
import tomllib
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

import yaml

MODES = ("tree", "timeline", "split")
ASPECTS = ("16:9", "9:16")
THEMES = ("parchment", "royal-velvet", "dark-doc", "encyclopedia")


@dataclass
class RenderConfig:
    preset: str | None = "julio-claudian"
    file: str | None = None
    mode: str = "split"
    theme: str = "dark-doc"
    aspect: str = "16:9"
    fps: int = 24
    duration: float = 12.0
    font_scale: float = 1.0
    grain: float = 0.10
    audio: str | None = None
    export_srt: bool = False
    output: str = "dynasty.mp4"
    width: int | None = None
    height: int | None = None
    year: float | None = None
    config: str | None = None

    def validate(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if self.theme not in THEMES:
            raise ValueError(f"theme must be one of {THEMES}")
        if self.aspect not in ASPECTS:
            raise ValueError(f"aspect must be one of {ASPECTS}")
        if not math.isfinite(self.fps) or self.fps < 1 or self.fps > 60:
            raise ValueError("fps must be between 1 and 60")
        if not math.isfinite(self.duration) or self.duration <= 0:
            raise ValueError("duration must be positive and finite")
        if self.font_scale <= 0:
            raise ValueError("font-scale must be positive")
        if self.grain < 0 or self.grain > 1:
            raise ValueError("grain must be between 0 and 1")

    def frame_size(self) -> tuple[int, int]:
        if self.width and self.height:
            return int(self.width), int(self.height)
        if self.aspect == "9:16":
            return 1080, 1920
        return 1920, 1080

    def to_cli(self) -> str:
        parts = ["dynasty"]
        if self.file:
            parts += ["--file", self.file]
        elif self.preset:
            parts += ["--preset", self.preset]
        parts += [
            "--mode",
            self.mode,
            "--theme",
            self.theme,
            "--aspect",
            self.aspect,
            "--fps",
            str(self.fps),
            "--duration",
            str(self.duration),
            "--font-scale",
            str(self.font_scale),
            "--grain",
            str(self.grain),
        ]
        if self.audio:
            parts += ["--audio", self.audio]
        if self.export_srt:
            parts.append("--export-srt")
        parts += ["--output", self.output]
        return " ".join(parts)


def _coerce(name: str, value: Any) -> Any:
    if value is None:
        return None
    if name in {"fps", "width", "height"}:
        return int(value)
    if name in {"duration", "font_scale", "grain", "year"}:
        return float(value)
    if name == "export_srt":
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)
    return value


def load_config_file(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix == ".toml":
        data = tomllib.loads(text)
    elif suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(text) or {}
    elif suffix == ".json":
        data = json.loads(text)
    else:
        raise ValueError("config file must be TOML, YAML, or JSON")
    if not isinstance(data, dict):
        raise ValueError("config root must be a mapping")
    if "render" in data and isinstance(data["render"], dict):
        merged = dict(data)
        merged.update(data["render"])
        data = merged
    aliases = {
        "font-scale": "font_scale",
        "export-srt": "export_srt",
        "start-year": "start_year",
    }
    out: dict[str, Any] = {}
    valid = {f.name for f in fields(RenderConfig)}
    for key, value in data.items():
        name = aliases.get(str(key), str(key).replace("-", "_"))
        if name in valid:
            out[name] = _coerce(name, value)
    return out


def merge_config(base: RenderConfig, overrides: dict[str, Any]) -> RenderConfig:
    data = asdict(base)
    for key, value in overrides.items():
        if value is None:
            continue
        if key in data:
            data[key] = _coerce(key, value)
    cfg = RenderConfig(**data)
    cfg.validate()
    return cfg
