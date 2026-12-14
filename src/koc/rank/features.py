"""Per-(step, resource) signals, each in [0, 1].

Relevance is the curator's judgement for now; CLAUDE.md plans to replace it
with embedding similarity plus re-ranking. Popularity is the OpenAlex
citation percentile within the publication year (a field-agnostic proxy for
the field x year percentile CLAUDE.md asks for); unknown popularity is
neutral (0.5) rather than a penalty, because web pages and videos have none.
"""

from __future__ import annotations

from dataclasses import dataclass

from koc.maps import Step
from koc.resources import Catalog, Resource

NEUTRAL = 0.5


@dataclass(frozen=True)
class Features:
    relevance: float
    level: float
    trust: float
    language: float
    popularity: float
    popularity_known: bool

    def as_dict(self) -> dict[str, float]:
        return {"relevance": self.relevance, "level": self.level, "trust": self.trust,
                "language": self.language, "popularity": self.popularity}


def step_band(step: Step) -> str:
    """'core' for the 14-15 core path, 'advanced' for 16-18 deepening steps."""
    return "advanced" if step.level else "core"


def extract(step: Step, r: Resource, catalog: Catalog, config: dict) -> Features:
    level_fit = config["level_fit"][step_band(step)]
    lang_fit = config["language_fit"]
    pop = r.popularity
    known = pop is not None and pop.percentile is not None
    return Features(
        relevance=r.relevance(step.id) / 3,
        level=float(level_fit[r.level]),
        trust=catalog.platform(r).trust,
        language=float(lang_fit.get(r.language, lang_fit["default"])),
        popularity=pop.percentile / 100 if known else NEUTRAL,
        popularity_known=known,
    )
