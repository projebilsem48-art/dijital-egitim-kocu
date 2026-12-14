"""Diversity-aware greedy selection.

A light stand-in for MMR until embeddings exist: a candidate whose publisher
is already in the selection is discounted, so three results do not all come
from the same source telling the same story.
"""

from __future__ import annotations

from typing import Callable, TypeVar

T = TypeVar("T")


def select_diverse(items: list[T], score: Callable[[T], float], group: Callable[[T], str],
                   k: int, penalty: float) -> list[tuple[T, float, int]]:
    """Pick up to ``k`` items greedily; returns (item, adjusted score, repeats)."""
    chosen: list[tuple[T, float, int]] = []
    pool = list(items)
    while pool and len(chosen) < k:
        def adjusted(it: T) -> tuple[float, int]:
            repeats = sum(1 for c, _, _ in chosen if group(c) == group(it))
            return score(it) * penalty ** repeats, repeats
        best = max(pool, key=lambda it: adjusted(it)[0])
        s, rep = adjusted(best)
        chosen.append((best, s, rep))
        pool.remove(best)
    return chosen
