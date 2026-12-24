"""Tree and timeline layout."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from dynasty.models import DynastyDoc, Person


@dataclass(slots=True)
class NodeLayout:
    person: Person
    x: float
    y: float
    r: float
    generation: int


@dataclass(slots=True)
class TreeLayout:
    nodes: dict[str, NodeLayout]
    generations: int
    bounds: tuple[float, float, float, float]


@dataclass(slots=True)
class LaneBar:
    label: str
    start: int
    end: int
    lane: int
    color: str
    ruler_id: str = ""


@dataclass(slots=True)
class TimelineLayout:
    bars: list[LaneBar] = field(default_factory=list)
    lanes: list[str] = field(default_factory=list)
    start_year: int = 0
    end_year: int = 1
    bounds: tuple[float, float, float, float] = (0, 0, 1, 1)

    def x_for_year(self, year: float) -> float:
        x0, _, x1, _ = self.bounds
        span = max(1, self.end_year - self.start_year)
        t = (year - self.start_year) / span
        t = min(1.0, max(0.0, t))
        return x0 + t * (x1 - x0)


def spouse_map(doc: DynastyDoc) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = defaultdict(list)
    for rel in doc.relations:
        if rel.type != "spouse":
            continue
        if rel.target not in mapping[rel.source]:
            mapping[rel.source].append(rel.target)
        if rel.source not in mapping[rel.target]:
            mapping[rel.target].append(rel.source)
    return mapping


def parent_map(doc: DynastyDoc) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = defaultdict(list)
    for rel in doc.relations:
        if rel.type in {"parent", "adopted"}:
            mapping[rel.target].append(rel.source)
    return mapping


def is_consort(person: Person, doc: DynastyDoc, spouses: dict[str, list[str]]) -> bool:
    if person.role == "consort":
        return True
    if person.role in {"ruler", "heir", "kin"}:
        return False
    rulers = {s.ruler for s in doc.successions}
    if person.id in rulers:
        return False
    parents = parent_map(doc)
    if parents.get(person.id):
        return False
    return bool(spouses.get(person.id))


def layout_tree(doc: DynastyDoc, bounds: tuple[float, float, float, float]) -> TreeLayout:
    x0, y0, x1, y1 = bounds
    width = max(1.0, x1 - x0)
    height = max(1.0, y1 - y0)
    spouses = spouse_map(doc)
    principals: dict[int, list[Person]] = defaultdict(list)
    consorts: list[Person] = []
    for person in doc.people:
        gen = int(person.generation or 0)
        if is_consort(person, doc, spouses):
            consorts.append(person)
        else:
            principals[gen].append(person)
    if not principals:
        for person in doc.people:
            principals[int(person.generation or 0)].append(person)
        consorts = []

    generations = (max(principals) + 1) if principals else 1
    for gen in principals:
        principals[gen].sort(key=lambda p: (p.born or 0, p.name))

    max_in_row = max((len(row) for row in principals.values()), default=1)
    row_factor = 3.6 if consorts else 2.7
    radius = min(width / (max_in_row * 3.4), height / (generations * row_factor), 44.0)
    radius = max(11.0, radius)

    nodes: dict[str, NodeLayout] = {}
    consort_rows: dict[int, int] = defaultdict(int)
    host_gen = {p.id: int(p.generation or 0) for row in principals.values() for p in row}
    pending_hosts: dict[str, int] = defaultdict(int)
    for person in consorts:
        for pid in spouses.get(person.id, []):
            if pid in host_gen:
                pending_hosts[pid] += 1
                break
    for pid, count in pending_hosts.items():
        gen = host_gen[pid]
        gen_count = max(1, len(principals.get(gen, [])))
        slot = width / gen_count
        per_row = max(1, int(slot / (radius * 2.1)))
        consort_rows[gen] = max(consort_rows[gen], (count + per_row - 1) // per_row)

    weights = [1.0 + 0.62 * consort_rows.get(gen, 0) for gen in range(generations)]
    total_w = sum(weights) or 1.0
    band_tops = []
    cursor = y0
    for weight in weights:
        band_tops.append(cursor)
        cursor += height * (weight / total_w)
    band_tops.append(y1)

    for gen, row in principals.items():
        n = max(1, len(row))
        band = band_tops[gen + 1] - band_tops[gen]
        y = band_tops[gen] + band * (0.30 if consort_rows.get(gen) else 0.42)
        for i, person in enumerate(row):
            x = x0 + (i + 0.5) * (width / n)
            nodes[person.id] = NodeLayout(
                person=person, x=x, y=y, r=radius, generation=gen
            )

    # Attach consorts beneath their principal spouse, spread if there are several.
    grouped: dict[str, list[Person]] = defaultdict(list)
    orphans: list[Person] = []
    for person in sorted(consorts, key=lambda p: (p.born or 0, p.name)):
        host = None
        for pid in spouses.get(person.id, []):
            if pid in nodes:
                host = pid
                break
        if host:
            grouped[host].append(person)
        else:
            orphans.append(person)

    for host_id, group in grouped.items():
        host = nodes[host_id]
        count = len(group)
        gen_count = max(1, len(principals.get(host.generation, [])))
        slot = width / gen_count
        cr = max(10.0, host.r * 0.78)
        per_row = max(1, int(slot / (cr * 2.3)))
        band = band_tops[host.generation + 1] - band_tops[host.generation]
        for i, person in enumerate(group):
            row_i = i // per_row
            col_i = i % per_row
            cols = min(per_row, count - row_i * per_row)
            spread = min(slot * 0.86 / max(1, cols), cr * 2.5)
            start_x = host.x - spread * (cols - 1) / 2
            x = start_x + col_i * spread
            x = min(x1 - cr, max(x0 + cr, x))
            y = min(y1 - cr * 1.6, host.y + band * 0.34 + row_i * (cr * 2.35))
            nodes[person.id] = NodeLayout(
                person=person,
                x=x,
                y=y,
                r=cr,
                generation=int(person.generation or host.generation),
            )

    consort_nodes = [nodes[p.id] for p in consorts if p.id in nodes]
    consort_nodes.sort(key=lambda n: n.x)
    for i in range(1, len(consort_nodes)):
        prev = consort_nodes[i - 1]
        cur = consort_nodes[i]
        min_gap = prev.r + cur.r + 8
        if abs(cur.y - prev.y) < (prev.r + cur.r) and cur.x - prev.x < min_gap:
            cur.x = prev.x + min_gap
            cur.x = min(x1 - cur.r, cur.x)

    if orphans:
        y = y1 - radius * 1.6
        for i, person in enumerate(orphans):
            x = x0 + (i + 0.5) * (width / len(orphans))
            nodes[person.id] = NodeLayout(
                person=person,
                x=x,
                y=y,
                r=radius * 0.86,
                generation=int(person.generation or 0),
            )

    return TreeLayout(nodes=nodes, generations=generations, bounds=bounds)


def layout_timeline(
    doc: DynastyDoc, bounds: tuple[float, float, float, float]
) -> TimelineLayout:
    lanes = [doc.house or doc.title]
    bars: list[LaneBar] = []
    color = doc.dynasties[0].color if doc.dynasties else "#C9A227"
    people = doc.person_map()
    for suc in doc.successions:
        person = people.get(suc.ruler)
        label = person.label() if person else suc.ruler
        bars.append(
            LaneBar(
                label=label,
                start=suc.start,
                end=max(suc.end, suc.start + 1),
                lane=0,
                color=color,
                ruler_id=suc.ruler,
            )
        )
    for dyn in doc.parallel:
        lane = len(lanes)
        lanes.append(dyn.name)
        for ruler in dyn.rulers:
            bars.append(
                LaneBar(
                    label=ruler.name,
                    start=ruler.start,
                    end=max(ruler.end, ruler.start + 1),
                    lane=lane,
                    color=dyn.color,
                )
            )
    return TimelineLayout(
        bars=bars,
        lanes=lanes,
        start_year=doc.start_year,
        end_year=doc.end_year,
        bounds=bounds,
    )


def appear_year(person: Person, doc: DynastyDoc) -> int:
    if person.born is not None:
        return person.born
    for suc in doc.successions:
        if suc.ruler == person.id:
            return suc.start
    return doc.start_year


def visibility(person: Person, doc: DynastyDoc, year: float, fade: float = 4.0) -> float:
    start = appear_year(person, doc)
    if year < start:
        return 0.0
    t = (year - start) / max(0.5, fade)
    if t >= 1:
        vis = 1.0
    else:
        vis = t * t * (3 - 2 * t)
    if person.died is not None and year > person.died:
        vis *= 0.55
    return vis


def generation_progress(doc: DynastyDoc, year: float) -> float:
    gens = [int(p.generation or 0) for p in doc.people]
    max_gen = max(gens) if gens else 0
    if max_gen == 0:
        return 1.0
    revealed = 0
    for gen in range(max_gen + 1):
        members = [p for p in doc.people if int(p.generation or 0) == gen]
        if any(appear_year(p, doc) <= year for p in members):
            revealed = gen
    return revealed / max_gen
