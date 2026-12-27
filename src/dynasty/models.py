"""Genealogy document model and loaders."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PRESET_DIR = Path(__file__).resolve().parent / "presets"
PRESET_IDS = ("julio-claudian", "tudors", "tokugawa")


class DocumentError(ValueError):
    """Raised when a genealogy document is invalid."""


@dataclass(slots=True)
class Person:
    id: str
    name: str
    born: int | None = None
    died: int | None = None
    title: str = ""
    dynasty: str = ""
    generation: int | None = None
    gender: str = ""
    monogram: str = ""
    name_native: str = ""
    notes: str = ""
    portrait: str | None = None
    role: str = ""
    short_name: str = ""

    def label(self) -> str:
        return self.short_name or self.name

    def initials(self) -> str:
        if self.monogram:
            return self.monogram[:3].upper()
        parts = [p for p in self.name.replace(".", " ").split() if p and p[0].isalpha()]
        skip = {"the", "of", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii"}
        core = [p for p in parts if p.lower() not in skip]
        if not core:
            core = parts or [self.name]
        if len(core) == 1:
            token = core[0]
            return token[:2].upper()
        return (core[0][0] + core[-1][0]).upper()


@dataclass(slots=True)
class Relation:
    type: str
    source: str
    target: str
    year: int | None = None
    label: str = ""


@dataclass(slots=True)
class Edge:
    type: str
    source: str
    target: str
    year: int | None = None
    label: str = ""


@dataclass(slots=True)
class Succession:
    ruler: str
    start: int
    end: int
    title: str = ""
    dynasty: str = ""


@dataclass(slots=True)
class ParallelRuler:
    name: str
    start: int
    end: int


@dataclass(slots=True)
class ParallelDynasty:
    id: str
    name: str
    color: str = "#C4A35A"
    rulers: list[ParallelRuler] = field(default_factory=list)


@dataclass(slots=True)
class Event:
    year: int
    title: str
    kind: str = "event"
    person: str = ""


@dataclass(slots=True)
class DynastyInfo:
    id: str
    name: str
    color: str = "#C9A227"


@dataclass(slots=True)
class DynastyDoc:
    id: str
    title: str
    subtitle: str = ""
    start_year: int = 0
    end_year: int = 1
    era: str = "ce"
    house: str = ""
    people: list[Person] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    successions: list[Succession] = field(default_factory=list)
    dynasties: list[DynastyInfo] = field(default_factory=list)
    parallel: list[ParallelDynasty] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    source_path: Path | None = field(default=None, repr=False, compare=False)

    def person_map(self) -> dict[str, Person]:
        return {p.id: p for p in self.people}

    def format_year(self, year: float | int) -> str:
        y = int(round(year))
        if self.era == "bce":
            if y < 0:
                return f"{abs(y)} BC"
            if y == 0:
                return "0"
            return f"AD {y}"
        if y < 0:
            return f"{abs(y)} BCE"
        return str(y)

    def active_succession(self, year: float) -> Succession | None:
        y = int(round(year))
        hits = [s for s in self.successions if s.start <= y <= s.end]
        if not hits:
            return None
        hits.sort(key=lambda s: (s.start, -(s.end - s.start)))
        return hits[-1]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "subtitle": self.subtitle,
            "start_year": self.start_year,
            "end_year": self.end_year,
            "era": self.era,
            "house": self.house,
            "dynasties": [
                {"id": d.id, "name": d.name, "color": d.color} for d in self.dynasties
            ],
            "people": [
                {
                    "id": p.id,
                    "name": p.name,
                    "born": p.born,
                    "died": p.died,
                    "title": p.title,
                    "dynasty": p.dynasty,
                    "generation": p.generation,
                    "gender": p.gender,
                    "monogram": p.monogram or p.initials(),
                    "name_native": p.name_native,
                    "notes": p.notes,
                    "role": p.role,
                    "short_name": p.short_name,
                }
                for p in self.people
            ],
            "relations": [
                {
                    "type": r.type,
                    "from": r.source,
                    "to": r.target,
                    "year": r.year,
                    "label": r.label,
                }
                for r in self.relations
            ],
            "edges": [
                {
                    "type": e.type,
                    "from": e.source,
                    "to": e.target,
                    "year": e.year,
                    "label": e.label,
                }
                for e in self.edges
            ],
            "successions": [
                {
                    "ruler": s.ruler,
                    "start": s.start,
                    "end": s.end,
                    "title": s.title,
                    "dynasty": s.dynasty,
                }
                for s in self.successions
            ],
            "parallel": [
                {
                    "id": d.id,
                    "name": d.name,
                    "color": d.color,
                    "rulers": [
                        {"name": r.name, "start": r.start, "end": r.end} for r in d.rulers
                    ],
                }
                for d in self.parallel
            ],
            "events": [
                {"year": e.year, "title": e.title, "kind": e.kind, "person": e.person}
                for e in self.events
            ],
        }


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _require(data: dict[str, Any], key: str) -> Any:
    if key not in data:
        raise DocumentError(f"missing required field: {key}")
    return data[key]


def parse_document(data: dict[str, Any]) -> DynastyDoc:
    if not isinstance(data, dict):
        raise DocumentError("document root must be a mapping")
    people_raw = _require(data, "people")
    if not isinstance(people_raw, list) or not people_raw:
        raise DocumentError("people must be a non-empty list")

    people: list[Person] = []
    seen: set[str] = set()
    for raw in people_raw:
        pid = str(_require(raw, "id"))
        if pid in seen:
            raise DocumentError(f"duplicate person id: {pid}")
        seen.add(pid)
        people.append(
            Person(
                id=pid,
                name=str(_require(raw, "name")),
                born=_as_int(raw.get("born")),
                died=_as_int(raw.get("died")),
                title=str(raw.get("title") or ""),
                dynasty=str(raw.get("dynasty") or data.get("id") or ""),
                generation=_as_int(raw.get("generation")),
                gender=str(raw.get("gender") or ""),
                monogram=str(raw.get("monogram") or ""),
                name_native=str(raw.get("name_native") or ""),
                notes=str(raw.get("notes") or ""),
                portrait=raw.get("portrait"),
                role=str(raw.get("role") or ""),
                short_name=str(raw.get("short_name") or ""),
            )
        )

    def _link(raw: dict[str, Any], kind: str) -> tuple[str, str]:
        source = str(raw.get("from") or raw.get("source") or "")
        target = str(raw.get("to") or raw.get("target") or "")
        if source not in seen or target not in seen:
            raise DocumentError(f"{kind} references unknown person: {source!r} -> {target!r}")
        return source, target

    relations: list[Relation] = []
    for raw in data.get("relations") or []:
        source, target = _link(raw, "relation")
        relations.append(
            Relation(
                type=str(raw.get("type") or "parent"),
                source=source,
                target=target,
                year=_as_int(raw.get("year")),
                label=str(raw.get("label") or ""),
            )
        )

    edges: list[Edge] = []
    for raw in data.get("edges") or []:
        source, target = _link(raw, "edge")
        etype = str(raw.get("type") or "alliance")
        if etype not in {"marriage", "alliance", "rivalry", "usurpation"}:
            raise DocumentError(f"unknown edge type: {etype}")
        edges.append(
            Edge(
                type=etype,
                source=source,
                target=target,
                year=_as_int(raw.get("year")),
                label=str(raw.get("label") or ""),
            )
        )

    successions: list[Succession] = []
    for raw in data.get("successions") or []:
        ruler = str(_require(raw, "ruler"))
        if ruler not in seen:
            raise DocumentError(f"succession references unknown ruler: {ruler}")
        successions.append(
            Succession(
                ruler=ruler,
                start=int(_require(raw, "start")),
                end=int(_require(raw, "end")),
                title=str(raw.get("title") or ""),
                dynasty=str(raw.get("dynasty") or data.get("id") or ""),
            )
        )

    dynasties = [
        DynastyInfo(
            id=str(raw.get("id") or data.get("id")),
            name=str(raw.get("name") or raw.get("id") or data.get("title")),
            color=str(raw.get("color") or "#C9A227"),
        )
        for raw in (data.get("dynasties") or [])
    ]

    parallel: list[ParallelDynasty] = []
    for raw in data.get("parallel") or []:
        rulers = [
            ParallelRuler(
                name=str(item.get("name") or "Unknown"),
                start=int(item["start"]),
                end=int(item["end"]),
            )
            for item in (raw.get("rulers") or [])
        ]
        parallel.append(
            ParallelDynasty(
                id=str(raw.get("id") or raw.get("name")),
                name=str(raw.get("name") or raw.get("id")),
                color=str(raw.get("color") or "#C4A35A"),
                rulers=rulers,
            )
        )

    events = [
        Event(
            year=int(raw["year"]),
            title=str(raw.get("title") or ""),
            kind=str(raw.get("kind") or "event"),
            person=str(raw.get("person") or ""),
        )
        for raw in (data.get("events") or [])
    ]

    start_year = _as_int(data.get("start_year"))
    end_year = _as_int(data.get("end_year"))
    if start_year is None:
        start_year = min((p.born for p in people if p.born is not None), default=0)
    if end_year is None:
        end_year = max((p.died for p in people if p.died is not None), default=start_year + 1)
    if end_year <= start_year:
        raise DocumentError("end_year must be greater than start_year")

    doc = DynastyDoc(
        id=str(data.get("id") or "dynasty"),
        title=str(data.get("title") or data.get("id") or "Dynasty"),
        subtitle=str(data.get("subtitle") or ""),
        start_year=start_year,
        end_year=end_year,
        era=str(data.get("era") or "ce"),
        house=str(data.get("house") or ""),
        people=people,
        relations=relations,
        edges=edges,
        successions=successions,
        dynasties=dynasties,
        parallel=parallel,
        events=events,
    )
    assign_generations(doc)
    return doc


def assign_generations(doc: DynastyDoc) -> None:
    children: dict[str, list[str]] = {p.id: [] for p in doc.people}
    parents: dict[str, list[str]] = {p.id: [] for p in doc.people}
    for rel in doc.relations:
        if rel.type in {"parent", "adopted"}:
            children[rel.source].append(rel.target)
            parents[rel.target].append(rel.source)

    computed: dict[str, int] = {}

    def depth(pid: str, stack: set[str]) -> int:
        if pid in computed:
            return computed[pid]
        if pid in stack:
            return 0
        stack.add(pid)
        pars = parents[pid]
        value = 0 if not pars else 1 + max(depth(p, stack) for p in pars)
        stack.remove(pid)
        computed[pid] = value
        return value

    for person in doc.people:
        if person.generation is None:
            person.generation = depth(person.id, set())
        else:
            computed[person.id] = person.generation

    # Keep explicit generations; only align a spouse when generation was inferred.
    people = doc.person_map()
    for rel in doc.relations:
        if rel.type != "spouse":
            continue
        a = people[rel.source]
        b = people[rel.target]
        if a.generation is None or b.generation is None:
            continue
        if a.role == "consort" and b.role != "consort":
            a.generation = b.generation
        elif b.role == "consort" and a.role != "consort":
            b.generation = a.generation


def load_path(path: str | Path) -> DynastyDoc:
    file_path = Path(path)
    if not file_path.is_file():
        raise DocumentError(f"file not found: {file_path}")
    text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(text)
    elif suffix == ".json":
        data = json.loads(text)
    else:
        raise DocumentError("genealogy file must be YAML or JSON")
    doc = parse_document(data)
    doc.source_path = file_path.absolute()
    return doc


def preset_path(preset_id: str) -> Path:
    slug = preset_id.strip().lower().replace("_", "-")
    path = PRESET_DIR / f"{slug}.yaml"
    if not path.is_file():
        known = ", ".join(PRESET_IDS)
        raise DocumentError(f"unknown preset {preset_id!r}; choose one of: {known}")
    return path


def load_preset(preset_id: str) -> DynastyDoc:
    return load_path(preset_path(preset_id))


def load_document(*, preset: str | None = None, file: str | None = None) -> DynastyDoc:
    if file:
        return load_path(file)
    return load_preset(preset or "julio-claudian")


def list_presets() -> list[str]:
    return list(PRESET_IDS)
