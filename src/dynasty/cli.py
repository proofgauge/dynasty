"""Command-line interface for dynasty."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dynasty.config import RenderConfig, load_config_file, merge_config
from dynasty.export import ExportError, export_animation, export_still, write_srt
from dynasty.html_preview import write_preview_html
from dynasty.models import DocumentError, list_presets, load_document
from dynasty.studio import serve
from dynasty.themes import list_themes


def _add_render_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--preset", choices=list_presets(), help="built-in historical preset")
    parser.add_argument("--file", help="YAML or JSON genealogy document")
    parser.add_argument("--mode", choices=["tree", "timeline", "split"], help="view mode")
    parser.add_argument(
        "--theme",
        choices=list_themes(),
        help="visual theme",
    )
    parser.add_argument("--aspect", choices=["16:9", "9:16"], help="frame aspect ratio")
    parser.add_argument("--fps", type=int, help="frames per second")
    parser.add_argument("--duration", type=float, help="animation duration in seconds")
    parser.add_argument("--font-scale", dest="font_scale", type=float, help="label scale")
    parser.add_argument("--grain", type=float, help="film grain amount, 0 to 1")
    parser.add_argument(
        "--audio",
        nargs="?",
        const="synth",
        help="mux an audio file, or synthesize a documentary bed if no path is given",
    )
    parser.add_argument(
        "--export-srt", dest="export_srt", action="store_true", help="write SRT captions"
    )
    parser.add_argument("--output", "-o", help="output path")
    parser.add_argument("--config", help="TOML, YAML, or JSON render config")
    parser.add_argument("--year", type=float, help="still frame year")
    parser.add_argument("--width", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--height", type=int, help=argparse.SUPPRESS)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dynasty",
        description="Animated historical family trees, succession, and parallel dynasty timelines.",
    )
    _add_render_flags(parser)
    sub = parser.add_subparsers(dest="command")

    preview = sub.add_parser(
        "preview-html", help="write a self-contained interactive HTML scrubber"
    )
    _add_render_flags(preview)

    poster = sub.add_parser("poster", help="export a static PNG or SVG poster")
    _add_render_flags(poster)
    poster.add_argument("--format", choices=["png", "svg"], default=None)

    studio = sub.add_parser("studio", help="launch the local web studio")
    studio.add_argument("--host", default="127.0.0.1")
    studio.add_argument("--port", type=int, default=8771)
    studio.add_argument("--no-open", action="store_true", help="do not open a browser")

    sub.add_parser("presets", help="list built-in presets")
    return parser


def _overrides_from_args(args: argparse.Namespace) -> dict:
    keys = [
        "preset",
        "file",
        "mode",
        "theme",
        "aspect",
        "fps",
        "duration",
        "font_scale",
        "grain",
        "audio",
        "output",
        "year",
        "width",
        "height",
        "config",
    ]
    out = {}
    for key in keys:
        if hasattr(args, key):
            value = getattr(args, key)
            if value is not None:
                out[key] = value
    if getattr(args, "export_srt", False):
        out["export_srt"] = True
    return out


def config_from_args(args: argparse.Namespace) -> RenderConfig:
    cfg = RenderConfig()
    file_values = {}
    config_path = getattr(args, "config", None)
    if config_path:
        file_values = load_config_file(config_path)
        cfg = merge_config(cfg, file_values)
    cfg = merge_config(cfg, _overrides_from_args(args))
    if cfg.file:
        cfg.preset = cfg.preset
    elif not cfg.preset:
        cfg.preset = "julio-claudian"
    return cfg


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "presets":
            for preset in list_presets():
                print(preset)
            return 0
        if args.command == "studio":
            serve(host=args.host, port=args.port, open_browser=not args.no_open)
            return 0

        cfg = config_from_args(args)
        doc = load_document(preset=cfg.preset, file=cfg.file)

        if args.command == "preview-html":
            output = cfg.output if cfg.output != "dynasty.mp4" else "dynasty-preview.html"
            if getattr(args, "output", None):
                output = args.output
            path = write_preview_html(doc, cfg, output)
            print(path)
            return 0

        if args.command == "poster":
            fmt = args.format
            output = args.output or cfg.output
            if output == "dynasty.mp4":
                output = f"{doc.id}-poster.{fmt or 'png'}"
            if fmt == "svg" and not str(output).endswith(".svg"):
                output = str(Path(output).with_suffix(".svg"))
            path = export_still(doc, cfg, output)
            print(path)
            return 0

        path = export_animation(doc, cfg)
        if cfg.export_srt and Path(cfg.output).suffix.lower() in {".png", ".svg"}:
            write_srt(doc, cfg, Path(cfg.output).with_suffix(".srt"))
        print(path)
        return 0
    except (DocumentError, ExportError, ValueError, OSError) as exc:
        print(f"dynasty: {exc}", file=sys.stderr)
        return 2
