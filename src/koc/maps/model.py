"""Data model and YAML loader for learning maps."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

# src/koc/maps/model.py -> repo root
DEFAULT_MAPS_DIR = Path(__file__).resolve().parents[3] / "data" / "maps"


@dataclass(frozen=True)
class Placement:
    """One multiple-choice question used to place a student on the map."""

    question: str
    options: tuple[str, ...]
    answer: int  # index into options


@dataclass(frozen=True)
class Step:
    id: int
    title: str
    prereq: tuple[int, ...] = ()
    recommended: tuple[int, ...] = ()
    goal: str | None = None
    level: str | None = None
    placement: Placement | None = None
    # "<curriculum id>:<item code>" references, see koc.curricula
    official: tuple[str, ...] = ()
    # Why this step goes beyond (or past) the official programs, if it does.
    beyond_official: str | None = None


@dataclass(frozen=True)
class LearningMap:
    id: str
    title: str
    steps: tuple[Step, ...]
    audience: str | None = None
    source: Path | None = field(default=None, compare=False)

    def step(self, step_id: int) -> Step:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise KeyError(step_id)


class MapFormatError(ValueError):
    """The YAML file does not have the expected shape."""


def _int_list(value: Any, where: str) -> tuple[int, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(
        isinstance(v, int) and not isinstance(v, bool) for v in value
    ):
        raise MapFormatError(f"{where}: expected a list of integers, got {value!r}")
    return tuple(value)


def _str_list(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise MapFormatError(f"{where}: expected a list of strings")
    return tuple(value)


def _parse_placement(raw: Any, sid: int) -> Placement | None:
    if raw is None:
        return None
    where = f"step {sid}.placement"
    if not isinstance(raw, dict):
        raise MapFormatError(f"{where}: expected a mapping")
    question, options, answer = raw.get("question"), raw.get("options"), raw.get("answer")
    if not isinstance(question, str) or not question.strip():
        raise MapFormatError(f"{where}.question is required")
    if (not isinstance(options, list) or not 2 <= len(options) <= 5
            or not all(isinstance(o, str) and o.strip() for o in options)):
        raise MapFormatError(f"{where}.options: expected 2-5 non-empty strings")
    if (not isinstance(answer, int) or isinstance(answer, bool)
            or not 0 <= answer < len(options)):
        raise MapFormatError(f"{where}.answer: expected an index into options")
    return Placement(question=question, options=tuple(options), answer=answer)


def _parse_step(raw: Any, index: int) -> Step:
    if not isinstance(raw, dict):
        raise MapFormatError(f"steps[{index}]: expected a mapping")
    sid = raw.get("id")
    if not isinstance(sid, int) or isinstance(sid, bool):
        raise MapFormatError(f"steps[{index}]: 'id' must be an integer")
    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        raise MapFormatError(f"step {sid}: 'title' is required")
    level = raw.get("level")
    beyond = raw.get("beyond_official")
    if beyond is not None and (not isinstance(beyond, str) or not beyond.strip()):
        raise MapFormatError(f"step {sid}.beyond_official: expected a non-empty string")
    return Step(
        id=sid,
        title=title,
        prereq=_int_list(raw.get("prereq"), f"step {sid}.prereq"),
        recommended=_int_list(raw.get("recommended"), f"step {sid}.recommended"),
        goal=raw.get("goal"),
        level=str(level) if level is not None else None,
        placement=_parse_placement(raw.get("placement"), sid),
        official=_str_list(raw.get("official"), f"step {sid}.official"),
        beyond_official=beyond,
    )


def parse_map(data: Any, source: Path | None = None) -> LearningMap:
    """Build a LearningMap from already-parsed YAML.

    Accepts either ``{map: {...}, steps: [...]}`` or a bare list of steps.
    Structural checks only; graph checks live in ``koc.maps.graph.validate``.
    """
    if isinstance(data, list):
        meta: dict[str, Any] = {}
        raw_steps = data
    elif isinstance(data, dict):
        meta = data.get("map") or {}
        raw_steps = data.get("steps")
    else:
        raise MapFormatError("map file must be a mapping or a list of steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise MapFormatError("map must contain a non-empty 'steps' list")

    default_id = source.stem if source else "map"
    return LearningMap(
        id=str(meta.get("id", default_id)),
        title=str(meta.get("title", default_id)),
        audience=meta.get("audience"),
        steps=tuple(_parse_step(r, i) for i, r in enumerate(raw_steps)),
        source=source,
    )


def resolve_map_path(name_or_path: str, maps_dir: Path | None = None) -> Path:
    """Accept a map name (``black_holes``) or a path to a YAML file."""
    p = Path(name_or_path)
    if p.suffix in {".yaml", ".yml"} or p.exists():
        return p
    return (maps_dir or DEFAULT_MAPS_DIR) / f"{name_or_path}.yaml"


def load_map(name_or_path: str | Path, maps_dir: Path | None = None) -> LearningMap:
    path = resolve_map_path(str(name_or_path), maps_dir)
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return parse_map(data, source=path)
