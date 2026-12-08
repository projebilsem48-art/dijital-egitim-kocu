"""Official curriculum documents and links from map steps to their items.

Each ``data/curricula/<id>.yaml`` holds one official document and the items
(learning outcomes / content statements) we cite from it, quoted verbatim.
A map step refers to items as ``"<document id>:<item code>"``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from koc.maps import LearningMap, MapValidationError

DEFAULT_CURRICULA_DIR = Path(__file__).resolve().parents[2] / "data" / "curricula"
STATUSES = {"current", "superseded"}
REQUIRED = ("id", "short", "country", "country_name", "issuer", "title", "year", "url",
            "retrieved", "status", "license", "language", "items")


class CurriculumFormatError(ValueError):
    """A curriculum file does not have the expected shape."""


@dataclass(frozen=True)
class Item:
    code: str
    text: str
    excerpt: str | None = None
    tr: str | None = None  # unofficial Turkish translation for non-Turkish items
    page: int | None = None
    url: str | None = None  # item-specific page, if the source has one


@dataclass(frozen=True)
class Curriculum:
    id: str
    short: str  # short display label, e.g. "MEB Astronomi ve Uzay Bilimleri (2026)"
    country: str
    country_name: str
    issuer: str
    title: str
    year: int
    url: str
    retrieved: str
    status: str
    license: str
    language: str
    items: tuple[Item, ...]

    def item(self, code: str) -> Item:
        for it in self.items:
            if it.code == code:
                return it
        raise KeyError(code)

    def item_url(self, item: Item) -> str:
        if item.url:
            return item.url
        if item.page and self.url.lower().endswith(".pdf"):
            return f"{self.url}#page={item.page}"
        return self.url


def _str(raw: dict[str, Any], key: str, where: str) -> str:
    value = raw.get(key)
    if isinstance(value, date):
        value = value.isoformat()
    if not isinstance(value, str) or not value.strip():
        raise CurriculumFormatError(f"{where}: '{key}' must be a non-empty string")
    return value


def parse_curriculum(raw: Any, where: str = "curriculum") -> Curriculum:
    if not isinstance(raw, dict):
        raise CurriculumFormatError(f"{where}: expected a mapping")
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise CurriculumFormatError(f"{where}: missing fields {missing}")
    if not str(raw["url"]).startswith("https://"):
        raise CurriculumFormatError(f"{where}: url must be https")
    if raw["status"] not in STATUSES:
        raise CurriculumFormatError(f"{where}: status must be one of {sorted(STATUSES)}")
    if not isinstance(raw["items"], list) or not raw["items"]:
        raise CurriculumFormatError(f"{where}: 'items' must be a non-empty list")

    items = []
    for i, it in enumerate(raw["items"]):
        w = f"{where}.items[{i}]"
        if not isinstance(it, dict):
            raise CurriculumFormatError(f"{w}: expected a mapping")
        page = it.get("page")
        if page is not None and (not isinstance(page, int) or page < 1):
            raise CurriculumFormatError(f"{w}: 'page' must be a positive integer")
        url = it.get("url")
        if url is not None and not str(url).startswith("https://"):
            raise CurriculumFormatError(f"{w}: url must be https")
        items.append(Item(
            code=_str(it, "code", w), text=_str(it, "text", w),
            excerpt=it.get("excerpt"), tr=it.get("tr"), page=page, url=url,
        ))
        if raw["language"] != "tr" and not items[-1].tr:
            raise CurriculumFormatError(f"{w}: non-Turkish items need a 'tr' translation")
    codes = [it.code for it in items]
    if len(set(codes)) != len(codes):
        raise CurriculumFormatError(f"{where}: duplicate item codes")

    return Curriculum(
        id=_str(raw, "id", where), short=_str(raw, "short", where), country=_str(raw, "country", where),
        country_name=_str(raw, "country_name", where), issuer=_str(raw, "issuer", where),
        title=_str(raw, "title", where), year=int(raw["year"]), url=raw["url"],
        retrieved=_str(raw, "retrieved", where), status=raw["status"],
        license=_str(raw, "license", where), language=_str(raw, "language", where),
        items=tuple(items),
    )


def load_curricula(directory: Path | None = None) -> dict[str, Curriculum]:
    directory = directory or DEFAULT_CURRICULA_DIR
    out: dict[str, Curriculum] = {}
    for path in sorted(directory.glob("*.yaml")):
        with path.open(encoding="utf-8") as fh:
            cur = parse_curriculum(yaml.safe_load(fh), where=path.name)
        if cur.id != path.stem:
            raise CurriculumFormatError(f"{path.name}: id '{cur.id}' must match file name")
        out[cur.id] = cur
    return out


def resolve(ref: str, curricula: dict[str, Curriculum]) -> tuple[Curriculum, Item]:
    doc_id, sep, code = ref.partition(":")
    if not sep or doc_id not in curricula:
        raise KeyError(ref)
    return curricula[doc_id], curricula[doc_id].item(code)


def validate_official(lmap: LearningMap, curricula: dict[str, Curriculum]) -> None:
    """Every official reference must resolve; every step needs a reference or
    an explicit note saying why it goes beyond the official programs."""
    problems = []
    for s in lmap.steps:
        for ref in s.official:
            try:
                resolve(ref, curricula)
            except KeyError:
                problems.append(f"step {s.id}: unknown curriculum reference '{ref}'")
        if not s.official and not s.beyond_official:
            problems.append(f"step {s.id}: needs 'official' references or a 'beyond_official' note")
    if problems:
        raise MapValidationError("; ".join(problems))
