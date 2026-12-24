"""Static SVG poster export."""

from __future__ import annotations

from xml.sax.saxutils import escape

from dynasty.config import RenderConfig
from dynasty.layout import layout_timeline, layout_tree, visibility
from dynasty.models import DynastyDoc
from dynasty.render import regions
from dynasty.themes import Theme, get_theme


def _hex(color: tuple[int, int, int]) -> str:
    return f"#{color[0]:02x}{color[1]:02x}{color[2]:02x}"


def render_svg(doc: DynastyDoc, cfg: RenderConfig, year: float | None = None) -> str:
    cfg.validate()
    theme = get_theme(cfg.theme)
    width, height = cfg.frame_size()
    y = float(doc.end_year if year is None else year)
    regs = regions(cfg, (width, height))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="100%" height="100%" fill="{_hex(theme.bg)}"/>',
        f'<text x="{width * 0.035:.1f}" y="{height * 0.055:.1f}" fill="{_hex(theme.ink)}" '
        f'font-family="Noto Serif, Liberation Serif, serif" font-size="{height * 0.038:.1f}" '
        f'font-weight="700">{escape(doc.title)}</text>',
        f'<text x="{width * 0.035:.1f}" y="{height * 0.085:.1f}" fill="{_hex(theme.muted)}" '
        f'font-family="Noto Serif, serif" font-size="{height * 0.018:.1f}">'
        f"{escape(doc.subtitle)}</text>",
        f'<text x="{width * 0.96:.1f}" y="{height * 0.055:.1f}" text-anchor="end" '
        f'fill="{_hex(theme.gold)}" font-family="Noto Serif, serif" '
        f'font-size="{height * 0.04:.1f}">{escape(doc.format_year(y))}</text>',
    ]
    suc = doc.active_succession(y)
    active_id = suc.ruler if suc else None
    if cfg.mode in {"tree", "split"}:
        tree = layout_tree(doc, regs["tree"])
        parts.extend(_svg_tree(doc, tree, theme, y, active_id))
    if cfg.mode in {"timeline", "split"}:
        timeline = layout_timeline(doc, regs["timeline"])
        parts.extend(_svg_timeline(doc, timeline, theme, y, active_id))
    parts.extend(_svg_scrubber(doc, theme, y, regs["scrubber"]))
    parts.append("</svg>")
    return "\n".join(parts)



def _svg_tree(doc, tree, theme: Theme, year: float, active_id: str | None) -> list[str]:
    out: list[str] = []
    vis = {pid: visibility(node.person, doc, year) for pid, node in tree.nodes.items()}
    for rel in doc.relations:
        if rel.source not in tree.nodes or rel.target not in tree.nodes:
            continue
        if min(vis[rel.source], vis[rel.target]) <= 0.02:
            continue
        a = tree.nodes[rel.source]
        b = tree.nodes[rel.target]
        color = theme.marriage if rel.type == "spouse" else theme.line
        if rel.type == "adopted":
            color = theme.gold
        out.append(
            f'<line x1="{a.x:.1f}" y1="{a.y:.1f}" x2="{b.x:.1f}" y2="{b.y:.1f}" '
            f'stroke="{_hex(color)}" stroke-width="2" opacity="0.85"/>'
        )
    edge_colors = {
        "marriage": theme.marriage,
        "alliance": theme.alliance,
        "rivalry": theme.rivalry,
        "usurpation": theme.usurpation,
    }
    for edge in doc.edges:
        if edge.year is not None and year < edge.year:
            continue
        if edge.source not in tree.nodes or edge.target not in tree.nodes:
            continue
        a = tree.nodes[edge.source]
        b = tree.nodes[edge.target]
        color = edge_colors.get(edge.type, theme.line)
        dash = ' stroke-dasharray="6 4"' if edge.type in {"rivalry", "alliance"} else ""
        out.append(
            f'<path d="M {a.x:.1f} {a.y:.1f} Q {(a.x + b.x) / 2:.1f} '
            f'{(a.y + b.y) / 2 - 20:.1f} {b.x:.1f} {b.y:.1f}" fill="none" '
            f'stroke="{_hex(color)}" stroke-width="2.4"{dash}/>'
        )
    for pid, node in tree.nodes.items():
        alpha = vis[pid]
        if alpha <= 0.02:
            continue
        stroke = theme.gold if pid == active_id else theme.medallion
        out.append(
            f'<circle cx="{node.x:.1f}" cy="{node.y:.1f}" r="{node.r:.1f}" '
            f'fill="{_hex(theme.medallion_inner)}" stroke="{_hex(stroke)}" '
            f'stroke-width="{4 if pid == active_id else 3}" opacity="{alpha:.2f}"/>'
        )
        out.append(
            f'<text x="{node.x:.1f}" y="{node.y + 4:.1f}" text-anchor="middle" '
            f'fill="{_hex(theme.ink)}" font-family="Noto Serif, serif" '
            f'font-size="{node.r * 0.7:.1f}" font-weight="700" opacity="{alpha:.2f}">'
            f"{escape(node.person.initials())}</text>"
        )
        out.append(
            f'<text x="{node.x:.1f}" y="{node.y + node.r + 16:.1f}" text-anchor="middle" '
            f'fill="{_hex(theme.ink)}" font-family="Noto Serif, serif" '
            f'font-size="{max(10, node.r * 0.38):.1f}" opacity="{alpha:.2f}">'
            f"{escape(node.person.name)}</text>"
        )
    return out


def _svg_timeline(doc, timeline, theme: Theme, year: float, active_id: str | None) -> list[str]:
    out: list[str] = []
    x0, y0, x1, y1 = timeline.bounds
    lanes = max(1, len(timeline.lanes))
    lane_h = (y1 - y0) / lanes
    for i, lane in enumerate(timeline.lanes):
        ly0 = y0 + i * lane_h
        out.append(
            f'<rect x="{x0:.1f}" y="{ly0:.1f}" width="{x1 - x0:.1f}" height="{lane_h - 6:.1f}" '
            f'rx="6" fill="{_hex(theme.panel)}" opacity="0.7"/>'
        )
        out.append(
            f'<text x="{x0 + 8:.1f}" y="{ly0 + 16:.1f}" fill="{_hex(theme.gold)}" '
            f'font-family="Noto Serif, serif" font-size="13">{escape(lane)}</text>'
        )
        for bar in timeline.bars:
            if bar.lane != i or bar.start > year:
                continue
            bx0 = timeline.x_for_year(max(bar.start, doc.start_year))
            bx1 = timeline.x_for_year(min(bar.end, year, doc.end_year))
            color = theme.spotlight if bar.ruler_id == active_id else theme.gold
            out.append(
                f'<rect x="{bx0:.1f}" y="{ly0 + lane_h * 0.38:.1f}" '
                f'width="{max(3, bx1 - bx0):.1f}" height="{max(8, lane_h * 0.38):.1f}" '
                f'rx="4" fill="{_hex(color)}" opacity="0.9"/>'
            )
    px = timeline.x_for_year(year)
    out.append(
        f'<line x1="{px:.1f}" y1="{y0:.1f}" x2="{px:.1f}" y2="{y1:.1f}" '
        f'stroke="{_hex(theme.accent)}" stroke-width="2"/>'
    )
    return out


def _svg_scrubber(doc, theme: Theme, year: float, bounds) -> list[str]:
    x0, y0, x1, y1 = bounds
    mid = (y0 + y1) / 2
    span = max(1, doc.end_year - doc.start_year)
    t = (year - doc.start_year) / span
    px = x0 + (x1 - x0) * min(1.0, max(0.0, t))
    return [
        f'<rect x="{x0:.1f}" y="{mid - 4:.1f}" width="{x1 - x0:.1f}" height="8" rx="4" '
        f'fill="{_hex(theme.panel)}"/>',
        f'<rect x="{x0:.1f}" y="{mid - 4:.1f}" width="{max(0, px - x0):.1f}" height="8" rx="4" '
        f'fill="{_hex(theme.scrubber)}"/>',
        f'<circle cx="{px:.1f}" cy="{mid:.1f}" r="8" fill="{_hex(theme.gold)}"/>',
        f'<text x="{x0:.1f}" y="{y1:.1f}" fill="{_hex(theme.muted)}" font-size="12">'
        f"{escape(doc.format_year(doc.start_year))}</text>",
        f'<text x="{x1:.1f}" y="{y1:.1f}" text-anchor="end" fill="{_hex(theme.muted)}" '
        f'font-size="12">{escape(doc.format_year(doc.end_year))}</text>',
    ]
