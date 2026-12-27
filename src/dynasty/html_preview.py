"""Self-contained interactive HTML scrubber."""

from __future__ import annotations

import json
from pathlib import Path

from dynasty._output import source_paths, staged_output
from dynasty.config import RenderConfig
from dynasty.models import DynastyDoc
from dynasty.themes import get_theme


def build_preview_html(doc: DynastyDoc, cfg: RenderConfig) -> str:
    theme = get_theme(cfg.theme)
    payload = {
        "doc": doc.to_dict(),
        "mode": cfg.mode,
        "theme": {
            "id": theme.id,
            "bg": theme.bg,
            "bgAlt": theme.bg_alt,
            "ink": theme.ink,
            "muted": theme.muted,
            "gold": theme.gold,
            "accent": theme.accent,
            "medallion": theme.medallion,
            "inner": theme.medallion_inner,
            "line": theme.line,
            "marriage": theme.marriage,
            "alliance": theme.alliance,
            "rivalry": theme.rivalry,
            "usurpation": theme.usurpation,
            "panel": theme.panel,
            "scrubber": theme.scrubber,
        },
        "aspect": cfg.aspect,
        "fontScale": cfg.font_scale,
    }
    data = json.dumps(payload, ensure_ascii=False)
    return _HTML.replace("/*__DATA__*/", data)


def write_preview_html(doc: DynastyDoc, cfg: RenderConfig, path: str | Path) -> Path:
    out = Path(path)
    with staged_output(out, inputs=source_paths(doc, cfg)) as staged:
        html = build_preview_html(doc, cfg)
        if staged.write_text(html, encoding="utf-8") != len(html):
            raise OSError("Incomplete HTML preview")
    return out


_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>dynasty preview</title>
<style>
  :root { color-scheme: dark; }
  html, body { margin: 0; height: 100%; background: #0c0d10; color: #ece7dc;
    font-family: "Noto Serif", "Liberation Serif", Georgia, serif; }
  header { display: flex; justify-content: space-between; align-items: baseline;
    padding: 14px 20px 8px; }
  h1 { font-size: 22px; margin: 0; font-weight: 700; }
  #yearLabel { color: #d4b05c; font-size: 22px; }
  #stage { display: block; width: min(100vw, 1280px); margin: 0 auto; background: #111; }
  .controls { max-width: 1280px; margin: 10px auto 24px; padding: 0 16px; }
  input[type=range] { width: 100%; }
  .row { display: flex; gap: 12px; align-items: center; color: #b7b1a4; font-size: 13px; }
  #caption { min-height: 1.4em; margin-top: 8px; color: #cfc6b4; }
</style>
</head>
<body>
<header>
  <div>
    <h1 id="title">dynasty</h1>
    <div id="subtitle"></div>
  </div>
  <div id="yearLabel"></div>
</header>
<canvas id="stage" width="1280" height="720"></canvas>
<div class="controls">
  <div class="row"><span id="startY"></span><input id="scrub" type="range" min="0" max="1000" value="1000"/><span id="endY"></span></div>
  <div id="caption"></div>
</div>
<script>
const DATA = /*__DATA__*/;
const doc = DATA.doc;
const theme = DATA.theme;
const canvas = document.getElementById("stage");
const ctx = canvas.getContext("2d");
if (DATA.aspect === "9:16") { canvas.width = 720; canvas.height = 1280; }
const people = Object.fromEntries(doc.people.map(p => [p.id, p]));
const gens = {};
for (const p of doc.people) {
  const g = p.generation || 0;
  (gens[g] ||= []).push(p);
}
const maxGen = Math.max(...Object.keys(gens).map(Number), 0);

function rgb(c, a=1) { return `rgba(${c[0]},${c[1]},${c[2]},${a})`; }
function formatYear(y) {
  y = Math.round(y);
  if (doc.era === "bce") {
    if (y < 0) return Math.abs(y) + " BC";
    if (y === 0) return "0";
    return "AD " + y;
  }
  return y < 0 ? Math.abs(y) + " BCE" : String(y);
}
function appear(p) { return p.born ?? doc.start_year; }
function vis(p, year) {
  const start = appear(p);
  if (year < start) return 0;
  let v = Math.min(1, (year - start) / 4);
  if (p.died != null && year > p.died) v *= 0.55;
  return v;
}
function activeSuc(year) {
  const y = Math.round(year);
  const hits = (doc.successions || []).filter(s => s.start <= y && y <= s.end);
  return hits[0] || null;
}
function layoutTree(bounds) {
  const [x0,y0,x1,y1] = bounds;
  const nodes = {};
  const generations = maxGen + 1;
  const width = x1 - x0, height = y1 - y0;
  let maxRow = 1;
  for (const g of Object.keys(gens)) maxRow = Math.max(maxRow, gens[g].length);
  let r = Math.min(width / (maxRow * 3.1), height / (generations * 3.4), 42);
  r = Math.max(10, r);
  for (const [g, row] of Object.entries(gens)) {
    const n = row.length;
    const y = y0 + (Number(g) + 0.55) * (height / generations);
    row.forEach((p, i) => {
      nodes[p.id] = {p, x: x0 + (i + 0.5) * (width / n), y, r};
    });
  }
  return nodes;
}
function regions() {
  const w = canvas.width, h = canvas.height;
  const pad = w * 0.04, header = h * 0.12, scrub = h * 0.08;
  const top = header, bottom = h - scrub;
  if (DATA.mode === "tree") return {tree:[pad, top, w-pad, bottom], timeline:null};
  if (DATA.mode === "timeline") return {tree:null, timeline:[pad, top, w-pad, bottom]};
  if (DATA.aspect === "9:16") {
    const mid = top + (bottom-top)*0.58;
    return {tree:[pad, top, w-pad, mid-8], timeline:[pad, mid+8, w-pad, bottom]};
  }
  const split = pad + (w-2*pad)*0.60;
  return {tree:[pad, top, split-8, bottom], timeline:[split+8, top, w-pad, bottom]};
}
function drawTree(nodes, year, activeId) {
  for (const rel of doc.relations || []) {
    const a = nodes[rel.from], b = nodes[rel.to];
    if (!a || !b) continue;
    const alpha = Math.min(vis(a.p, year), vis(b.p, year));
    if (alpha < 0.03) continue;
    ctx.strokeStyle = rgb(rel.type === "spouse" ? theme.marriage : theme.line, 0.8 * alpha);
    ctx.lineWidth = rel.type === "spouse" ? 3 : 2;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  }
  const edgeColor = {marriage: theme.marriage, alliance: theme.alliance, rivalry: theme.rivalry, usurpation: theme.usurpation};
  for (const e of doc.edges || []) {
    if (e.year != null && year < e.year) continue;
    const a = nodes[e.from], b = nodes[e.to];
    if (!a || !b) continue;
    const alpha = Math.min(vis(a.p, year), vis(b.p, year));
    if (alpha < 0.03) continue;
    ctx.strokeStyle = rgb(edgeColor[e.type] || theme.line, alpha);
    ctx.setLineDash(e.type === "rivalry" || e.type === "alliance" ? [6,4] : []);
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.quadraticCurveTo((a.x+b.x)/2, (a.y+b.y)/2 - 18, b.x, b.y);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  for (const node of Object.values(nodes)) {
    const alpha = vis(node.p, year);
    if (alpha < 0.03) continue;
    const spot = node.p.id === activeId;
    ctx.beginPath();
    ctx.fillStyle = rgb(theme.inner, alpha);
    ctx.strokeStyle = rgb(spot ? theme.gold : theme.medallion, alpha);
    ctx.lineWidth = spot ? 4 : 3;
    ctx.arc(node.x, node.y, node.r * (spot ? 1.1 : 1), 0, Math.PI*2);
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = rgb(theme.ink, alpha);
    ctx.font = `700 ${Math.round(node.r * 0.7 * DATA.fontScale)}px serif`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(node.p.monogram || node.p.name.slice(0,2), node.x, node.y);
    ctx.font = `${Math.round(Math.max(10, node.r * 0.36) * DATA.fontScale)}px serif`;
    ctx.fillText(node.p.name, node.x, node.y + node.r + 14);
  }
}
function drawTimeline(bounds, year, activeId) {
  const [x0,y0,x1,y1] = bounds;
  const lanes = [doc.house || doc.title, ...(doc.parallel || []).map(d => d.name)];
  const laneH = (y1-y0) / lanes.length;
  const span = Math.max(1, doc.end_year - doc.start_year);
  const xFor = yr => x0 + ((Math.min(doc.end_year, Math.max(doc.start_year, yr)) - doc.start_year) / span) * (x1-x0);
  lanes.forEach((lane, i) => {
    const ly = y0 + i * laneH;
    ctx.fillStyle = rgb(theme.panel, 0.7);
    ctx.fillRect(x0, ly, x1-x0, laneH-6);
    ctx.fillStyle = rgb(theme.gold, 0.95);
    ctx.font = "13px serif"; ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillText(lane, x0+8, ly+4);
  });
  (doc.successions || []).forEach(s => {
    if (s.start > year) return;
    const p = people[s.ruler];
    const bx0 = xFor(s.start), bx1 = xFor(Math.min(s.end, year));
    ctx.fillStyle = rgb(s.ruler === activeId ? theme.gold : theme.scrubber, 0.9);
    ctx.fillRect(bx0, y0 + laneH*0.4, Math.max(3, bx1-bx0), laneH*0.38);
    if (p && bx1-bx0 > 50) {
      ctx.fillStyle = rgb(theme.ink, 0.9);
      ctx.font = "11px sans-serif";
      ctx.fillText(p.name, bx0+4, y0 + laneH*0.42);
    }
  });
  (doc.parallel || []).forEach((dyn, di) => {
    (dyn.rulers || []).forEach(r => {
      if (r.start > year) return;
      const ly = y0 + (di+1) * laneH;
      const bx0 = xFor(r.start), bx1 = xFor(Math.min(r.end, year));
      ctx.fillStyle = rgb(theme.gold, 0.55);
      ctx.fillRect(bx0, ly + laneH*0.4, Math.max(3, bx1-bx0), laneH*0.38);
    });
  });
  const px = xFor(year);
  ctx.strokeStyle = rgb(theme.accent, 0.95);
  ctx.beginPath(); ctx.moveTo(px, y0); ctx.lineTo(px, y1); ctx.stroke();
}
function draw(year) {
  const w = canvas.width, h = canvas.height;
  const g = ctx.createLinearGradient(0,0,0,h);
  g.addColorStop(0, rgb(theme.bg));
  g.addColorStop(1, rgb(theme.bgAlt));
  ctx.fillStyle = g; ctx.fillRect(0,0,w,h);
  ctx.fillStyle = rgb(theme.ink);
  ctx.font = `700 ${Math.round(28 * DATA.fontScale)}px serif`;
  ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
  ctx.fillText(doc.title, w*0.04, h*0.06);
  ctx.fillStyle = rgb(theme.muted);
  ctx.font = `${Math.round(14 * DATA.fontScale)}px serif`;
  ctx.fillText(doc.subtitle || "", w*0.04, h*0.095);
  ctx.fillStyle = rgb(theme.gold);
  ctx.font = `700 ${Math.round(28 * DATA.fontScale)}px serif`;
  ctx.textAlign = "right";
  ctx.fillText(formatYear(year), w*0.96, h*0.06);
  const suc = activeSuc(year);
  const regs = regions();
  if (regs.tree) drawTree(layoutTree(regs.tree), year, suc && suc.ruler);
  if (regs.timeline) drawTimeline(regs.timeline, year, suc && suc.ruler);
  const past = (doc.events || []).filter(e => doc.start_year <= e.year && e.year <= year)
    .sort((a, b) => a.year - b.year);
  document.getElementById("caption").textContent = past.length ? past[past.length-1].title : (doc.subtitle || "");
  document.getElementById("yearLabel").textContent = formatYear(year);
}
const scrub = document.getElementById("scrub");
function yearFromScrub() {
  const t = Number(scrub.value) / 1000;
  return doc.start_year + (doc.end_year - doc.start_year) * t;
}
document.getElementById("title").textContent = doc.title;
document.getElementById("subtitle").textContent = doc.subtitle || "";
document.getElementById("startY").textContent = formatYear(doc.start_year);
document.getElementById("endY").textContent = formatYear(doc.end_year);
scrub.addEventListener("input", () => draw(yearFromScrub()));
draw(yearFromScrub());
</script>
</body>
</html>
"""
