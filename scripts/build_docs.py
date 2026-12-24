"""Generate README proof sheet and demo GIF."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from dynasty.config import RenderConfig
from dynasty.export import export_gif
from dynasty.models import load_preset
from dynasty.render import render_frame

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def _font(size: int, bold: bool = False):
    path = (
        "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf"
    )
    try:
        return ImageFont.truetype(path, size=size)
    except OSError:
        return ImageFont.load_default()


def build_proof_sheet() -> Path:
    tiles = [
        ("julio-claudian", "dark-doc", "split", 41, "Julio-Claudian · dark-doc · split"),
        ("tudors", "parchment", "tree", 1558, "Tudors · parchment · tree"),
        ("tokugawa", "royal-velvet", "timeline", 1716, "Tokugawa · royal-velvet · timeline"),
        ("tudors", "encyclopedia", "split", 1603, "Tudors · encyclopedia · split"),
        ("julio-claudian", "parchment", "tree", 14, "Julio-Claudian · parchment · tree"),
        ("tokugawa", "dark-doc", "split", 1867, "Tokugawa · dark-doc · split"),
    ]
    tile_w, tile_h = 640, 360
    cols, rows = 3, 2
    pad = 18
    header = 78
    sheet = Image.new(
        "RGB",
        (cols * tile_w + (cols + 1) * pad, header + rows * tile_h + (rows + 1) * pad + 28),
        (16, 18, 22),
    )
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 16), "dynasty  1.0.0", font=_font(28, bold=True), fill=(232, 220, 190))
    draw.text(
        (pad, 50),
        "Animated family trees, succession, and parallel dynasty timelines",
        font=_font(16),
        fill=(168, 160, 146),
    )
    for i, (preset, theme, mode, year, caption) in enumerate(tiles):
        doc = load_preset(preset)
        cfg = RenderConfig(
            preset=preset,
            theme=theme,
            mode=mode,
            aspect="16:9",
            grain=0.08,
            width=tile_w,
            height=tile_h,
        )
        frame = render_frame(doc, cfg, year=year, size=(tile_w, tile_h))
        r, c = divmod(i, cols)
        x = pad + c * (tile_w + pad)
        y = header + pad + r * (tile_h + pad + 18)
        sheet.paste(frame, (x, y))
        draw.text((x, y + tile_h + 2), caption, font=_font(13), fill=(196, 184, 160))
    out = DOCS / "proof-sheet.png"
    DOCS.mkdir(parents=True, exist_ok=True)
    sheet.save(out, format="PNG", optimize=True)
    if out.stat().st_size > 1_200_000:
        sheet = sheet.convert("P", palette=Image.Palette.ADAPTIVE, colors=192)
        sheet.save(out, format="PNG", optimize=True)
    return out


def build_demo_gif() -> Path:
    doc = load_preset("tudors")
    cfg = RenderConfig(
        preset="tudors",
        mode="split",
        theme="dark-doc",
        aspect="16:9",
        fps=6,
        duration=4.0,
        grain=0.04,
        width=480,
        height=270,
        output=str(DOCS / "demo.gif"),
    )
    DOCS.mkdir(parents=True, exist_ok=True)
    raw = DOCS / "demo-raw.gif"
    export_gif(doc, cfg, raw)
    path = DOCS / "demo.gif"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw),
            "-vf",
            "fps=6,scale=480:-1:flags=lanczos,split[s0][s1];"
            "[s0]palettegen=max_colors=96:stats_mode=diff[p];"
            "[s1][p]paletteuse=dither=bayer:bayer_scale=4",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    raw.unlink(missing_ok=True)
    if path.stat().st_size > 1_500_000:
        tmp = DOCS / "demo-small.gif"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(path),
                "-vf",
                "fps=5,scale=400:-1:flags=lanczos,split[s0][s1];"
                "[s0]palettegen=max_colors=64:stats_mode=diff[p];"
                "[s1][p]paletteuse=dither=none",
                str(tmp),
            ],
            check=True,
            capture_output=True,
        )
        tmp.replace(path)
    return path


def main() -> None:
    proof = build_proof_sheet()
    demo = build_demo_gif()
    print(f"{proof} {proof.stat().st_size}")
    print(f"{demo} {demo.stat().st_size}")


if __name__ == "__main__":
    main()
