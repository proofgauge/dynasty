"""Frame renderer for trees, timelines, and split documentary views."""

from __future__ import annotations

import zlib
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from dynasty.config import RenderConfig
from dynasty.fonts import has_cjk, load_font, text_size
from dynasty.layout import (
    TimelineLayout,
    TreeLayout,
    layout_timeline,
    layout_tree,
    parent_map,
    spouse_map,
    visibility,
)
from dynasty.models import DynastyDoc, Person
from dynasty.themes import Theme, get_theme


def _pixel_box(x0: float, y0: float, x1: float, y1: float) -> tuple[int, int, int, int]:
    # Pillow 10 can invert the one-pixel strip between the rounded caps
    # when its extent is fractional. Round only at the raster boundary.
    return round(x0), round(y0), round(x1), round(y1)


def ease_in_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def year_at(doc: DynastyDoc, progress: float) -> float:
    p = ease_in_out(progress)
    return doc.start_year + (doc.end_year - doc.start_year) * p


def regions(
    cfg: RenderConfig, size: tuple[int, int]
) -> dict[str, tuple[float, float, float, float]]:
    w, h = size
    header_h = h * (0.14 if h > w else 0.125)
    scrub_h = h * 0.09
    pad = w * 0.035
    top = header_h
    bottom = h - scrub_h
    if cfg.mode == "tree":
        return {
            "header": (0, 0, w, header_h),
            "tree": (pad, top, w - pad, bottom - h * 0.02),
            "timeline": (0, 0, 0, 0),
            "scrubber": (pad, h - scrub_h, w - pad, h - h * 0.018),
        }
    if cfg.mode == "timeline":
        return {
            "header": (0, 0, w, header_h),
            "tree": (0, 0, 0, 0),
            "timeline": (pad, top, w - pad, bottom - h * 0.02),
            "scrubber": (pad, h - scrub_h, w - pad, h - h * 0.018),
        }
    if cfg.aspect == "9:16":
        mid = top + (bottom - top) * 0.58
        return {
            "header": (0, 0, w, header_h),
            "tree": (pad, top, w - pad, mid - h * 0.01),
            "timeline": (pad, mid + h * 0.01, w - pad, bottom - h * 0.01),
            "scrubber": (pad, h - scrub_h, w - pad, h - h * 0.018),
        }
    split = pad + (w - 2 * pad) * 0.60
    return {
        "header": (0, 0, w, header_h),
        "tree": (pad, top, split - pad * 0.4, bottom - h * 0.02),
        "timeline": (split + pad * 0.3, top, w - pad, bottom - h * 0.02),
        "scrubber": (pad, h - scrub_h, w - pad, h - h * 0.018),
    }


@lru_cache(maxsize=16)
def _background(width: int, height: int, theme_id: str, grain: float) -> Image.Image:
    theme = get_theme(theme_id)
    # Python randomizes string hashes between processes. A stable seed
    # keeps separately rendered clips on the same background texture.
    seed = zlib.crc32(f"{theme_id}/{width}/{height}".encode())
    rng = np.random.default_rng(seed)
    nx = np.arange(width)[None, :] / max(1, width - 1)
    ny = np.arange(height)[:, None] / max(1, height - 1)
    vignette = 0.72 + 0.28 * (1 - ((nx - 0.5) ** 2 + (ny - 0.5) ** 2) * 1.6)
    vignette = np.clip(vignette, 0.45, 1.0)
    base = np.zeros((height, width, 3), dtype=np.float32)
    for i in range(3):
        mix = 0.55 + 0.45 * ny
        base[:, :, i] = theme.bg[i] * (1 - mix) + theme.bg_alt[i] * mix
        base[:, :, i] *= vignette
    noise = rng.normal(0, 8.0 + 18.0 * grain, (height, width, 1)).astype(np.float32)
    if theme_id == "parchment":
        fiber = rng.normal(0, 6.0, (height, width, 1)).astype(np.float32)
        noise = noise + fiber
    base = np.clip(base + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(base, mode="RGB")
    if grain > 0:
        g = rng.integers(0, 255, (height, width), dtype=np.uint8)
        grain_img = Image.fromarray(g, mode="L").convert("RGB")
        img = Image.blend(img, grain_img, min(0.18, grain * 0.35))
    return img


def _rgba(color: tuple[int, int, int], alpha: int) -> tuple[int, int, int, int]:
    return (color[0], color[1], color[2], max(0, min(255, alpha)))


def _draw_centered(draw: ImageDraw.ImageDraw, xy, text: str, font, fill) -> None:
    w, h = text_size(draw, text, font)
    draw.text((xy[0] - w / 2, xy[1] - h / 2), text, font=font, fill=fill)


def _wrap(draw, text: str, font, max_w: float) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        trial = f"{cur} {word}"
        if text_size(draw, trial, font)[0] <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines[:2]


def _edge_color(theme: Theme, etype: str) -> tuple[int, int, int]:
    return {
        "marriage": theme.marriage,
        "alliance": theme.alliance,
        "rivalry": theme.rivalry,
        "usurpation": theme.usurpation,
        "parent": theme.line,
        "adopted": theme.gold,
        "spouse": theme.marriage,
    }.get(etype, theme.line)


def _bezier(p0, p1, p2, p3, steps: int = 18) -> list[tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _draw_polyline(draw, pts, fill, width: int) -> None:
    if len(pts) >= 2:
        draw.line(pts, fill=fill, width=width, joint="curve")


def _medallion(
    overlay: Image.Image,
    node_xy: tuple[float, float],
    radius: float,
    person: Person,
    theme: Theme,
    alpha: float,
    spotlight: bool,
    font_scale: float,
    side_label: bool = False,
) -> None:
    if alpha <= 0.02:
        return
    draw = ImageDraw.Draw(overlay, "RGBA")
    x, y = node_xy
    a = int(255 * alpha)
    r = radius * (1.12 if spotlight else 1.0)
    if spotlight:
        glow = Image.new("RGBA", overlay.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow, "RGBA")
        for i, mul in enumerate((2.4, 1.9, 1.5)):
            ga = int(50 * alpha / (i + 1))
            rr = r * mul
            gd.ellipse((x - rr, y - rr, x + rr, y + rr), fill=_rgba(theme.spotlight, ga))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(4, r * 0.35)))
        overlay.alpha_composite(glow)
        draw = ImageDraw.Draw(overlay, "RGBA")
    ring = theme.gold if spotlight else theme.medallion
    draw.ellipse((x - r, y - r, x + r, y + r), fill=_rgba(ring, a))
    inner = r * 0.82
    fill = theme.medallion_inner
    draw.ellipse((x - inner, y - inner, x + inner, y + inner), fill=_rgba(fill, a))
    mono = person.initials()
    font = load_font(int(r * 0.72 * font_scale), bold=True, serif=theme.serif)
    ink = theme.ink if theme.id in {"parchment", "encyclopedia"} else theme.gold
    _draw_centered(draw, (x, y - r * 0.04), mono, font, _rgba(ink, a))
    name_font = load_font(
        int(max(10, r * 0.38 * font_scale)),
        bold=spotlight,
        serif=theme.serif,
        cjk=has_cjk(person.name),
    )
    label = person.label()
    if side_label:
        name_font = load_font(
            int(max(10, r * 0.55 * font_scale)), bold=spotlight, serif=theme.serif
        )
        draw.text((x + r + 6, y - 6), label, font=name_font, fill=_rgba(theme.ink, a))
        return
    max_w = r * 3.6
    lines = _wrap(draw, label, name_font, max_w)
    ty = y + r + 4
    for line in lines:
        _draw_centered(draw, (x, ty + 7), line, name_font, _rgba(theme.ink, a))
        ty += text_size(draw, line, name_font)[1] + 1
    if person.title and r >= 20:
        title_font = load_font(int(max(9, r * 0.26 * font_scale)), serif=False)
        _draw_centered(
            draw, (x, ty + 6), person.title, title_font, _rgba(theme.muted, int(a * 0.9))
        )


def _draw_tree(
    overlay: Image.Image,
    doc: DynastyDoc,
    tree: TreeLayout,
    theme: Theme,
    year: float,
    font_scale: float,
    active_id: str | None,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    vis = {pid: visibility(node.person, doc, year) for pid, node in tree.nodes.items()}

    def node_vis(pid: str) -> float:
        return vis.get(pid, 0.0)

    spouses = spouse_map(doc)
    parents = parent_map(doc)
    drawn_spouse: set[tuple[str, str]] = set()
    for rel in doc.relations:
        if rel.type != "spouse":
            continue
        pair = tuple(sorted((rel.source, rel.target)))
        if pair in drawn_spouse:
            continue
        drawn_spouse.add(pair)
        if rel.source not in tree.nodes or rel.target not in tree.nodes:
            continue
        a = min(node_vis(rel.source), node_vis(rel.target))
        if a <= 0.02:
            continue
        n0 = tree.nodes[rel.source]
        n1 = tree.nodes[rel.target]
        color = _rgba(theme.marriage, int(220 * a))
        draw.line((n0.x, n0.y, n1.x, n1.y), fill=color, width=2)
        mx, my = (n0.x + n1.x) / 2, (n0.y + n1.y) / 2
        s = 4
        draw.polygon([(mx, my - s), (mx + s, my), (mx, my + s), (mx - s, my)], fill=color)

    drawn_child: set[str] = set()
    adopted = {
        (rel.source, rel.target) for rel in doc.relations if rel.type == "adopted"
    }
    for child_id, pars in parents.items():
        if child_id in drawn_child or child_id not in tree.nodes:
            continue
        visible_pars = [p for p in pars if p in tree.nodes and node_vis(p) > 0.02]
        if not visible_pars or node_vis(child_id) <= 0.02:
            continue
        drawn_child.add(child_id)
        child = tree.nodes[child_id]
        a = min(node_vis(child_id), max(node_vis(p) for p in visible_pars))
        # Prefer a single drop from the parental couple.
        pair = None
        for p in visible_pars:
            for q in spouses.get(p, []):
                if q in visible_pars:
                    pair = (p, q)
                    break
            if pair:
                break
        if pair:
            n0 = tree.nodes[pair[0]]
            n1 = tree.nodes[pair[1]]
            sx, sy = (n0.x + n1.x) / 2, (n0.y + n1.y) / 2
        else:
            host = tree.nodes[visible_pars[0]]
            sx, sy = host.x, host.y + host.r
        is_adopted = any((p, child_id) in adopted for p in visible_pars)
        color = _rgba(theme.gold if is_adopted else theme.line, int(200 * a))
        mid_y = (sy + child.y) / 2
        pts = _bezier(
            (sx, sy), (sx, mid_y), (child.x, mid_y), (child.x, child.y - child.r)
        )
        if is_adopted:
            for i in range(0, len(pts) - 1, 2):
                _draw_polyline(draw, pts[i : i + 2], color, 2)
        else:
            _draw_polyline(draw, pts, color, 2)

    for edge in doc.edges:
        if edge.year is not None and year < edge.year:
            continue
        if edge.source not in tree.nodes or edge.target not in tree.nodes:
            continue
        a = min(node_vis(edge.source), node_vis(edge.target))
        if a <= 0.02:
            continue
        n0 = tree.nodes[edge.source]
        n1 = tree.nodes[edge.target]
        color = _rgba(_edge_color(theme, edge.type), int(230 * a))
        mx = (n0.x + n1.x) / 2
        my = (n0.y + n1.y) / 2 - 18
        pts = _bezier((n0.x, n0.y), (n0.x, my), (n1.x, my), (n1.x, n1.y), steps=20)
        width = 3 if edge.type in {"rivalry", "usurpation"} else 2
        if edge.type == "usurpation":
            zig = []
            for i, (x, y) in enumerate(pts):
                zig.append((x, y + (4 if i % 2 == 0 else -4)))
            _draw_polyline(draw, zig, color, width)
        elif edge.type == "rivalry":
            for i in range(0, len(pts) - 1, 2):
                _draw_polyline(draw, pts[i : i + 2], color, width)
        else:
            _draw_polyline(draw, pts, color, width)

    for suc in doc.successions:
        node = tree.nodes.get(suc.ruler)
        if not node or node_vis(suc.ruler) <= 0.02:
            continue
        a = node_vis(suc.ruler)
        progress = 0.0
        if year >= suc.start:
            progress = min(
                1.0,
                max(0.0, (min(year, suc.end) - suc.start) / max(1, suc.end - suc.start)),
            )
        bbox = (
            node.x - node.r - 4,
            node.y - node.r - 4,
            node.x + node.r + 4,
            node.y + node.r + 4,
        )
        draw.arc(bbox, start=-90, end=270, fill=_rgba(theme.muted, int(80 * a)), width=3)
        if progress > 0:
            draw.arc(
                bbox,
                start=-90,
                end=-90 + 360 * progress,
                fill=_rgba(theme.gold, int(240 * a)),
                width=3,
            )

    for pid, node in tree.nodes.items():
        _medallion(
            overlay,
            (node.x, node.y),
            node.r,
            node.person,
            theme,
            node_vis(pid),
            spotlight=(pid == active_id),
            font_scale=font_scale,
            side_label=(tree.generations >= 8 and node.r < 22),
        )


def _draw_timeline(
    overlay: Image.Image,
    doc: DynastyDoc,
    timeline: TimelineLayout,
    theme: Theme,
    year: float,
    font_scale: float,
    active_id: str | None,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    x0, y0, x1, y1 = timeline.bounds
    lanes = max(1, len(timeline.lanes))
    lane_h = (y1 - y0) / lanes
    label_font = load_font(int(13 * font_scale), bold=True, serif=theme.serif)
    small = load_font(int(11 * font_scale), serif=False)
    for i, lane in enumerate(timeline.lanes):
        ly0 = y0 + i * lane_h
        padding_scale = min(1.0, lane_h / 32.0)
        ly1 = ly0 + lane_h - 6 * padding_scale
        draw.rounded_rectangle(
            _pixel_box(x0, ly0, x1, ly1),
            radius=6,
            fill=_rgba(theme.panel, 150),
        )
        draw.text((x0 + 8, ly0 + 4), lane, font=label_font, fill=_rgba(theme.gold, 230))
        bar_top = ly0 + lane_h * 0.38
        bar_bot = ly1 - 8 * padding_scale
        for bar in timeline.bars:
            if bar.lane != i:
                continue
            if bar.end < doc.start_year or bar.start > year + 0.01:
                continue
            bx0 = timeline.x_for_year(max(bar.start, doc.start_year))
            bx1 = timeline.x_for_year(min(bar.end, year, doc.end_year)) - 2
            if bx1 <= bx0:
                continue
            active = bar.ruler_id == active_id or (
                bar.lane == 0 and bar.start <= year <= bar.end
            )
            base = tuple(int(c) for c in _parse_hex(bar.color))
            shade = 1.0 if (bar.start % 2 == 0) else 0.82
            color = (
                theme.spotlight
                if active
                else tuple(max(0, min(255, int(c * shade))) for c in base)
            )
            alpha = 245 if active else 200
            draw.rounded_rectangle(
                _pixel_box(bx0, bar_top, max(bx0 + 3, bx1), bar_bot),
                radius=3,
                fill=_rgba(color, alpha),
            )
            if bx1 - bx0 > 28:
                name = bar.label.split()[-1] if len(bar.label) > 14 else bar.label
                tw, _ = text_size(draw, name, small)
                if tw < (bx1 - bx0 - 8):
                    ink = (
                        (24, 18, 12)
                        if theme.id in {"parchment", "encyclopedia"}
                        else theme.ink
                    )
                    draw.text((bx0 + 4, bar_top + 2), name, font=small, fill=_rgba(ink, 235))
    play_x = timeline.x_for_year(year)
    draw.line((play_x, y0, play_x, y1), fill=_rgba(theme.accent, 230), width=2)


def _parse_hex(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) != 6:
        return (196, 163, 90)
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def _draw_header(
    overlay: Image.Image,
    doc: DynastyDoc,
    theme: Theme,
    year: float,
    cfg: RenderConfig,
    active: Person | None,
    suc_title: str,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    w, h = overlay.size
    portrait = h > w
    title_font = load_font(
        int(h * (0.028 if portrait else 0.034) * cfg.font_scale), bold=True, serif=True
    )
    sub_font = load_font(int(h * 0.016 * cfg.font_scale), serif=True)
    year_font = load_font(
        int(h * (0.028 if portrait else 0.038) * cfg.font_scale), bold=True, serif=True
    )
    draw.text((w * 0.035, h * 0.016), doc.title, font=title_font, fill=_rgba(theme.ink, 245))
    subtitle = doc.subtitle or doc.house
    draw.text((w * 0.035, h * 0.052), subtitle, font=sub_font, fill=_rgba(theme.muted, 230))
    year_label = doc.format_year(year)
    yw, _ = text_size(draw, year_label, year_font)
    year_x = w * 0.965 - yw
    title_w, _ = text_size(draw, doc.title, title_font)
    if year_x < w * 0.035 + title_w + 16:
        year_x = w * 0.965 - yw
        draw.text((w * 0.035, h * 0.078), year_label, font=year_font, fill=_rgba(theme.gold, 250))
    else:
        draw.text((year_x, h * 0.016), year_label, font=year_font, fill=_rgba(theme.gold, 250))
    if active:
        spot = f"{active.name}"
        if suc_title:
            spot = f"{active.name}  ·  {suc_title}"
        sw, _ = text_size(draw, spot, sub_font)
        draw.text((w * 0.965 - sw, h * 0.052), spot, font=sub_font, fill=_rgba(theme.accent, 240))


def _draw_scrubber(
    overlay: Image.Image,
    doc: DynastyDoc,
    theme: Theme,
    year: float,
    bounds: tuple[float, float, float, float],
    font_scale: float,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    x0, y0, x1, y1 = bounds
    mid = (y0 + y1) / 2
    draw.rounded_rectangle(
        _pixel_box(x0, mid - 4, x1, mid + 4), radius=4, fill=_rgba(theme.panel, 200)
    )
    span = max(1, doc.end_year - doc.start_year)
    t = (year - doc.start_year) / span
    px = x0 + (x1 - x0) * min(1.0, max(0.0, t))
    draw.rounded_rectangle(
        _pixel_box(x0, mid - 4, px, mid + 4), radius=4, fill=_rgba(theme.scrubber, 230)
    )
    r = 9
    draw.ellipse((px - r, mid - r, px + r, mid + r), fill=_rgba(theme.gold, 255))
    tick_font = load_font(int(12 * font_scale), serif=False)
    start_l = doc.format_year(doc.start_year)
    end_l = doc.format_year(doc.end_year)
    draw.text((x0, y1 - 16), start_l, font=tick_font, fill=_rgba(theme.muted, 220))
    ew, _ = text_size(draw, end_l, tick_font)
    draw.text((x1 - ew, y1 - 16), end_l, font=tick_font, fill=_rgba(theme.muted, 220))
    now = doc.format_year(year)
    nw, _ = text_size(draw, now, tick_font)
    draw.text((px - nw / 2, y0 - 2), now, font=tick_font, fill=_rgba(theme.ink, 240))
    # Event ticks
    for event in doc.events:
        et = (event.year - doc.start_year) / span
        if 0 <= et <= 1:
            ex = x0 + (x1 - x0) * et
            draw.line((ex, mid - 8, ex, mid + 8), fill=_rgba(theme.accent, 160), width=1)


def _caption(doc: DynastyDoc, year: float) -> str:
    past = [e for e in doc.events if doc.start_year <= e.year <= year]
    if past:
        return max(reversed(past), key=lambda event: event.year).title
    suc = doc.active_succession(year)
    if suc:
        person = doc.person_map().get(suc.ruler)
        name = person.name if person else suc.ruler
        return f"{name} reigns"
    return doc.subtitle


def render_frame(
    doc: DynastyDoc,
    cfg: RenderConfig,
    *,
    year: float | None = None,
    progress: float | None = None,
    size: tuple[int, int] | None = None,
) -> Image.Image:
    cfg.validate()
    theme = get_theme(cfg.theme)
    width, height = size or cfg.frame_size()
    if year is None:
        if progress is None:
            progress = 1.0
        year = year_at(doc, progress)
    bg = _background(width, height, theme.id, round(cfg.grain, 3)).copy()
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    regs = regions(cfg, (width, height))
    suc = doc.active_succession(year)
    active_id = suc.ruler if suc else None
    active = doc.person_map().get(active_id) if active_id else None
    suc_title = suc.title if suc else ""

    if cfg.mode in {"tree", "split"}:
        tree = layout_tree(doc, regs["tree"])
        _draw_tree(overlay, doc, tree, theme, year, cfg.font_scale, active_id)
    if cfg.mode in {"timeline", "split"}:
        timeline = layout_timeline(doc, regs["timeline"])
        _draw_timeline(overlay, doc, timeline, theme, year, cfg.font_scale, active_id)

    _draw_header(overlay, doc, theme, year, cfg, active, suc_title)
    _draw_scrubber(overlay, doc, theme, year, regs["scrubber"], cfg.font_scale)

    caption = _caption(doc, year)
    draw = ImageDraw.Draw(overlay, "RGBA")
    cap_font = load_font(int(height * 0.016 * cfg.font_scale), serif=True)
    draw.text(
        (width * 0.035, height * (0.100 if height > width else 0.078)),
        caption,
        font=cap_font,
        fill=_rgba(theme.muted, 220),
    )

    framed = bg.convert("RGBA")
    framed.alpha_composite(overlay)
    rgb = framed.convert("RGB")
    if cfg.grain > 0:
        arr = np.asarray(rgb).astype(np.int16)
        rng = np.random.default_rng(int(abs(year) * 10) + width)
        noise = rng.integers(-int(10 * cfg.grain + 1), int(10 * cfg.grain + 2), arr.shape[:2])
        arr = np.clip(arr + noise[:, :, None], 0, 255).astype(np.uint8)
        rgb = Image.fromarray(arr, mode="RGB")
    return rgb


def render_poster(doc: DynastyDoc, cfg: RenderConfig) -> Image.Image:
    return render_frame(doc, cfg, year=float(doc.end_year), progress=1.0)
