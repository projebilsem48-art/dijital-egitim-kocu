"""Candidate videos and written sources, and the publishers they come from.

Data lives in ``data/resources/<map id>.yaml`` (the candidate pool),
``data/resources/<map id>.popularity.json`` (citation snapshot written by
``koc popularity``) and ``config/platforms.yaml`` (publishers and the ethics
rules for videos). See those files for field descriptions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlparse

import yaml

from koc.maps import LearningMap

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESOURCES_DIR = ROOT / "data" / "resources"
DEFAULT_PLATFORMS = ROOT / "config" / "platforms.yaml"
DEFAULT_SUBTITLES_DIR = ROOT / "data" / "subtitles"

# How a foreign-language video is made accessible in Turkish:
#   subtitles  our Turkish WebVTT (data/subtitles/<id>.tr.vtt), translated from the
#              publisher's official English captions, shown on our ad-free player page
#   no_speech  no spoken words: our player page shows a Turkish explanatory note
#   publisher  the publisher has its own Turkish version (turkish_url)
#   none       no Turkish support yet
TURKISH_MODES = ("subtitles", "no_speech", "publisher", "none")

KINDS = ("video", "text")
FORMATS = {
    "video": ("video",),
    "text": ("article", "guide", "paper", "review", "book", "proceedings"),
}
LEVELS = ("sezgisel", "formüllü", "ileri")


class ResourceFormatError(ValueError):
    """A resource or platform file is malformed or breaks an admission rule."""


@dataclass(frozen=True)
class Platform:
    key: str
    name: str
    domains: tuple[str, ...]
    owner: str
    why: str
    nonprofit: bool
    ads: bool
    video: bool
    trust: float

    @property
    def video_allowed(self) -> bool:
        """Ethics rule for videos: non-profit or public body, and no ads."""
        return self.video and self.nonprofit and not self.ads


@dataclass(frozen=True)
class Popularity:
    cited_by: int
    percentile: int | None  # OpenAlex citation percentile within publication year
    fetched_at: str


@dataclass(frozen=True)
class Resource:
    id: str
    kind: str
    format: str
    title: str
    publisher: str
    language: str
    level: str
    steps: dict[int, int]
    license: str
    note: str
    url: str | None = None
    year: int | None = None
    authors: str | None = None
    doi: str | None = None
    openalex: str | None = None
    popularity: Popularity | None = field(default=None, compare=False)
    # videos only (see TURKISH_MODES)
    turkish: str | None = None
    turkish_url: str | None = None
    turkish_note: str | None = None
    video_file: str | None = None   # publisher's official file, played on our ad-free page
    captions_en: str | None = None  # official English captions our translation is based on
    update_note: str | None = None  # what changed since the resource was made (shown with it)

    @property
    def has_player(self) -> bool:
        return self.video_file is not None

    def relevance(self, step_id: int) -> int:
        return self.steps.get(step_id, 0)


@dataclass(frozen=True)
class Catalog:
    resources: tuple[Resource, ...]
    platforms: dict[str, Platform]
    checked: str

    def platform(self, r: Resource) -> Platform:
        return self.platforms[r.publisher]

    def for_step(self, step_id: int, kind: str) -> list[Resource]:
        return [r for r in self.resources if r.kind == kind and r.relevance(step_id) > 0]


# --- parsing -------------------------------------------------------------------


def _req(raw: dict, key: str, where: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ResourceFormatError(f"{where}: '{key}' zorunlu ve boş olamaz")
    return value.strip()


def parse_platforms(raw: object) -> dict[str, Platform]:
    if not isinstance(raw, dict) or not raw:
        raise ResourceFormatError("platforms: anahtar → platform eşlemesi bekleniyor")
    out = {}
    for key, p in raw.items():
        where = f"platform '{key}'"
        if not isinstance(p, dict):
            raise ResourceFormatError(f"{where}: eşleme bekleniyor")
        trust = p.get("trust")
        if not isinstance(trust, (int, float)) or not 0 <= trust <= 1:
            raise ResourceFormatError(f"{where}: 'trust' 0 ile 1 arasında olmalı")
        for flag in ("nonprofit", "ads", "video"):
            if not isinstance(p.get(flag), bool):
                raise ResourceFormatError(f"{where}: '{flag}' true/false olmalı")
        out[key] = Platform(
            key=key, name=_req(p, "name", where), domains=tuple(p.get("domains") or ()),
            owner=_req(p, "owner", where), why=_req(p, "why", where),
            nonprofit=p["nonprofit"], ads=p["ads"], video=p["video"], trust=float(trust),
        )
    return out


def _host_matches(url: str, domains: tuple[str, ...]) -> bool:
    host = urlparse(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in domains)


def parse_resource(raw: object, platforms: dict[str, Platform], index: int) -> Resource:
    if not isinstance(raw, dict):
        raise ResourceFormatError(f"kaynak #{index}: eşleme bekleniyor")
    rid = _req(raw, "id", f"kaynak #{index}")
    where = f"kaynak '{rid}'"
    kind = _req(raw, "kind", where)
    if kind not in KINDS:
        raise ResourceFormatError(f"{where}: 'kind' {KINDS} içinden olmalı")
    fmt = _req(raw, "format", where)
    if fmt not in FORMATS[kind]:
        raise ResourceFormatError(f"{where}: {kind} için 'format' {FORMATS[kind]} içinden olmalı")
    level = _req(raw, "level", where)
    if level not in LEVELS:
        raise ResourceFormatError(f"{where}: 'level' {LEVELS} içinden olmalı")
    publisher = _req(raw, "publisher", where)
    if publisher not in platforms:
        raise ResourceFormatError(f"{where}: yayıncı '{publisher}' config/platforms.yaml içinde yok")
    plat = platforms[publisher]
    if kind == "video" and not plat.video_allowed:
        raise ResourceFormatError(
            f"{where}: '{publisher}' video için onaylı değil (kâr amacı gütmeyen/kamu ve reklamsız olmalı)")

    url = raw.get("url")
    if url is not None:
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ResourceFormatError(f"{where}: 'url' https:// ile başlamalı")
        # DOI links resolve to the publisher, so they are accepted for any publisher
        if plat.domains and not _host_matches(url, (*plat.domains, "doi.org")):
            raise ResourceFormatError(f"{where}: bağlantı yayıncının alan adında değil: {url}")
    elif kind == "video" or fmt != "book":
        raise ResourceFormatError(f"{where}: 'url' zorunlu (yalnızca basılı kitapta olmayabilir)")

    steps = raw.get("steps")
    if not isinstance(steps, dict) or not steps:
        raise ResourceFormatError(f"{where}: 'steps' adım → alaka (1-3) eşlemesi olmalı")
    parsed_steps = {}
    for sid, rel in steps.items():
        if not isinstance(sid, int) or isinstance(sid, bool) or rel not in (1, 2, 3):
            raise ResourceFormatError(f"{where}: 'steps' içinde geçersiz giriş {sid!r}: {rel!r}")
        parsed_steps[sid] = rel

    year = raw.get("year")
    if year is not None and (not isinstance(year, int) or isinstance(year, bool)):
        raise ResourceFormatError(f"{where}: 'year' tam sayı olmalı")
    language = _req(raw, "language", where)
    if len(language) != 2:
        raise ResourceFormatError(f"{where}: 'language' iki harfli dil kodu olmalı")

    def opt(key: str) -> str | None:
        v = raw.get(key)
        return str(v).strip() if v is not None else None

    def own_https(key: str) -> str | None:
        v = opt(key)
        if v is not None and (not v.startswith("https://") or not _host_matches(v, plat.domains)):
            raise ResourceFormatError(f"{where}: '{key}' yayıncının alan adında bir https:// adresi olmalı")
        return v

    turkish = opt("turkish")
    video_file, turkish_url = own_https("video_file"), own_https("turkish_url")
    captions_en, turkish_note = own_https("captions_en"), opt("turkish_note")
    if kind == "video":
        if turkish not in TURKISH_MODES:
            raise ResourceFormatError(f"{where}: videolarda 'turkish' {TURKISH_MODES} içinden olmalı")
        if turkish == "subtitles" and not (video_file and captions_en):
            raise ResourceFormatError(f"{where}: altyazı için 'video_file' ve 'captions_en' zorunlu")
        if turkish == "no_speech" and not (video_file and turkish_note):
            raise ResourceFormatError(f"{where}: konuşmasız video için 'video_file' ve 'turkish_note' zorunlu")
        if turkish == "publisher" and not turkish_url:
            raise ResourceFormatError(f"{where}: yayıncının Türkçe sürümü için 'turkish_url' zorunlu")
    elif any((turkish, video_file, turkish_url, captions_en, turkish_note)):
        raise ResourceFormatError(f"{where}: Türkçe/oynatıcı alanları yalnızca videolarda kullanılır")

    return Resource(
        id=rid, kind=kind, format=fmt, title=_req(raw, "title", where), publisher=publisher,
        language=language, level=level, steps=parsed_steps,
        license=_req(raw, "license", where), note=_req(raw, "note", where),
        url=url, year=year, authors=opt("authors"), doi=opt("doi"), openalex=opt("openalex"),
        turkish=turkish, turkish_url=turkish_url, turkish_note=turkish_note,
        video_file=video_file, captions_en=captions_en, update_note=opt("update_note"),
    )


def parse_popularity(raw: object) -> dict[str, Popularity]:
    if not isinstance(raw, dict):
        raise ResourceFormatError("popülerlik dosyası: kaynak kimliği → kayıt eşlemesi bekleniyor")
    out = {}
    for rid, p in raw.items():
        if not isinstance(p, dict) or not isinstance(p.get("cited_by"), int):
            raise ResourceFormatError(f"popülerlik '{rid}': 'cited_by' tam sayı olmalı")
        pct = p.get("percentile")
        if pct is not None and not (isinstance(pct, int) and 0 <= pct <= 100):
            raise ResourceFormatError(f"popülerlik '{rid}': 'percentile' 0-100 olmalı")
        out[rid] = Popularity(cited_by=p["cited_by"], percentile=pct,
                              fetched_at=str(p.get("fetched_at", "")))
    return out


def parse_catalog(raw: object, platforms: dict[str, Platform],
                  popularity: dict[str, Popularity] | None = None) -> Catalog:
    if not isinstance(raw, dict) or not isinstance(raw.get("resources"), list):
        raise ResourceFormatError("kaynak dosyası: 'resources' listesi bekleniyor")
    popularity = popularity or {}
    resources = []
    seen: set[str] = set()
    for i, item in enumerate(raw["resources"], 1):
        r = parse_resource(item, platforms, i)
        if r.id in seen:
            raise ResourceFormatError(f"kaynak kimliği iki kez kullanılmış: '{r.id}'")
        seen.add(r.id)
        if r.id in popularity:
            r = replace(r, popularity=popularity[r.id])
        resources.append(r)
    unknown = set(popularity) - seen
    if unknown:
        raise ResourceFormatError(f"popülerlik dosyasında bilinmeyen kaynak: {sorted(unknown)}")
    return Catalog(resources=tuple(resources), platforms=platforms,
                   checked=str(raw.get("checked", "")))


def load_platforms(path: Path | None = None) -> dict[str, Platform]:
    path = path or DEFAULT_PLATFORMS
    return parse_platforms(yaml.safe_load(path.read_text(encoding="utf-8")))


def popularity_path(map_id: str, directory: Path | None = None) -> Path:
    return (directory or DEFAULT_RESOURCES_DIR) / f"{map_id}.popularity.json"


def load_catalog(map_id: str, directory: Path | None = None,
                 platforms_path: Path | None = None) -> Catalog:
    directory = directory or DEFAULT_RESOURCES_DIR
    raw = yaml.safe_load((directory / f"{map_id}.yaml").read_text(encoding="utf-8"))
    pop_file = popularity_path(map_id, directory)
    popularity = (parse_popularity(json.loads(pop_file.read_text(encoding="utf-8")))
                  if pop_file.exists() else {})
    return parse_catalog(raw, load_platforms(platforms_path), popularity)


def validate_resources(lmap: LearningMap, catalog: Catalog) -> None:
    """Every referenced step must exist in the map."""
    ids = {s.id for s in lmap.steps}
    for r in catalog.resources:
        missing = sorted(set(r.steps) - ids)
        if missing:
            raise ResourceFormatError(f"kaynak '{r.id}': haritada olmayan adım: {missing}")


# --- Turkish subtitles ------------------------------------------------------------


@dataclass(frozen=True)
class Cue:
    start: str  # "HH:MM:SS.mmm"
    end: str
    text: str


def _seconds(ts: str) -> float:
    h, m, rest = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_vtt(text: str, where: str = "altyazı") -> list[Cue]:
    """Minimal WebVTT reader/validator for our own subtitle files."""
    import re

    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    if not blocks or not blocks[0].startswith("WEBVTT"):
        raise ResourceFormatError(f"{where}: dosya 'WEBVTT' ile başlamalı")
    cues: list[Cue] = []
    timing = re.compile(r"^(\d{2}:\d{2}:\d{2}\.\d{3}) --> (\d{2}:\d{2}:\d{2}\.\d{3})$")
    for block in blocks[1:]:
        lines = block.split("\n")
        if lines[0].startswith("NOTE"):
            continue
        m = timing.match(lines[0])
        if not m or len(lines) < 2:
            raise ResourceFormatError(f"{where}: geçersiz altyazı bloğu: {lines[0]!r}")
        start, end = m.groups()
        if _seconds(end) <= _seconds(start):
            raise ResourceFormatError(f"{where}: bitiş başlangıçtan önce: {lines[0]}")
        if cues and _seconds(start) < _seconds(cues[-1].start):
            raise ResourceFormatError(f"{where}: altyazılar zaman sırasında değil: {lines[0]}")
        cues.append(Cue(start, end, "\n".join(lines[1:]).strip()))
    if not cues:
        raise ResourceFormatError(f"{where}: hiç altyazı yok")
    return cues


def subtitle_path(resource_id: str, directory: Path | None = None) -> Path:
    return (directory or DEFAULT_SUBTITLES_DIR) / f"{resource_id}.tr.vtt"


def load_subtitles(catalog: Catalog, directory: Path | None = None) -> dict[str, list[Cue]]:
    """Turkish cues for every video with ``turkish: subtitles``; files must exist and parse."""
    out = {}
    for r in catalog.resources:
        if r.turkish == "subtitles":
            path = subtitle_path(r.id, directory)
            if not path.exists():
                raise ResourceFormatError(f"kaynak '{r.id}': altyazı dosyası yok: {path.name}")
            out[r.id] = parse_vtt(path.read_text(encoding="utf-8"), path.name)
    return out
