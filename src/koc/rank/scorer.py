"""Baseline recommender: 3 videos and 3 written sources per learning step.

score = sum(weight_i * signal_i), weights from ``config/ranking.toml``
(provisional until learned from the gold set), then diversity-aware
selection. Every recommendation carries its signal breakdown so the site and
the CLI can answer "neden bu kaynak?".
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from koc.maps import LearningMap, Step
from koc.rank.features import Features, extract
from koc.rank.mmr import select_diverse
from koc.resources import ROOT, Catalog, Resource

DEFAULT_RANKING = ROOT / "config" / "ranking.toml"

SIGNAL_LABELS = {
    "relevance": "Konuyla ilgisi",
    "level": "Düzey uyumu",
    "trust": "Kaynak güveni",
    "language": "Dil (Türkçe öncelikli)",
    "popularity": "Popülerlik (atıf yüzdeliği)",
}


@dataclass(frozen=True)
class Recommendation:
    resource: Resource
    score: float
    features: Features
    contributions: dict[str, float]
    repeats: int  # earlier picks from the same publisher (diversity discount)


def load_config(path: Path | None = None) -> dict:
    with (path or DEFAULT_RANKING).open("rb") as f:
        config = tomllib.load(f)
    weights = config["weights"]
    if abs(sum(weights.values()) - 1) > 1e-6:
        raise ValueError("config/ranking.toml: ağırlıkların toplamı 1 olmalı")
    return config


def score(step: Step, r: Resource, catalog: Catalog, config: dict) -> Recommendation:
    f = extract(step, r, catalog, config)
    contributions = {k: config["weights"][k] * v for k, v in f.as_dict().items()}
    return Recommendation(r, sum(contributions.values()), f, contributions, 0)


def recommend(step: Step, catalog: Catalog, kind: str, config: dict) -> list[Recommendation]:
    sel = config["selection"]
    candidates = [rec for rec in (score(step, r, catalog, config)
                                  for r in catalog.for_step(step.id, kind)
                                  if r.relevance(step.id) >= sel["min_relevance"])
                  if rec.features.level >= sel["min_level_fit"]]
    # deterministic order for ties: score, then id
    candidates.sort(key=lambda rec: (-rec.score, rec.resource.id))
    picked = select_diverse(candidates, score=lambda rec: rec.score,
                            group=lambda rec: rec.resource.publisher,
                            k=sel["per_kind"], penalty=sel["same_publisher_penalty"])
    return [Recommendation(rec.resource, s, rec.features, rec.contributions, rep)
            for rec, s, rep in picked]


def recommend_map(lmap: LearningMap, catalog: Catalog,
                  config: dict) -> dict[int, dict[str, list[Recommendation]]]:
    return {s.id: {kind: recommend(s, catalog, kind, config) for kind in ("video", "text")}
            for s in lmap.steps}
