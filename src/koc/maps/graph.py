"""Prerequisite graph checks and deterministic topological ordering."""

from __future__ import annotations

import heapq
from collections import Counter

from koc.maps.model import LearningMap


class MapValidationError(ValueError):
    """The learning map's prerequisite graph is invalid."""


class CycleError(MapValidationError):
    def __init__(self, cycle: list[int]):
        self.cycle = cycle
        super().__init__("prerequisite cycle: " + " -> ".join(map(str, cycle)))


def _find_cycle(edges: dict[int, tuple[int, ...]]) -> list[int] | None:
    """Return one cycle as [a, b, ..., a] following prereq edges, or None."""
    WHITE, GRAY, BLACK = 0, 1, 2
    color = dict.fromkeys(edges, WHITE)
    stack: list[int] = []

    def dfs(node: int) -> list[int] | None:
        color[node] = GRAY
        stack.append(node)
        for nxt in sorted(edges[node]):
            if color[nxt] == GRAY:
                return stack[stack.index(nxt):] + [nxt]
            if color[nxt] == WHITE and (found := dfs(nxt)):
                return found
        stack.pop()
        color[node] = BLACK
        return None

    for node in sorted(edges):
        if color[node] == WHITE and (found := dfs(node)):
            return found
    return None


def validate(lmap: LearningMap) -> None:
    """Raise MapValidationError (or CycleError) if the graph is invalid."""
    dupes = sorted(i for i, n in Counter(s.id for s in lmap.steps).items() if n > 1)
    if dupes:
        raise MapValidationError(f"duplicate step ids: {dupes}")

    ids = {s.id for s in lmap.steps}
    problems: list[str] = []
    for s in lmap.steps:
        for kind, refs in (("prereq", s.prereq), ("recommended", s.recommended)):
            if s.id in refs:
                problems.append(f"step {s.id} lists itself in {kind}")
            missing = sorted(set(refs) - ids)
            if missing:
                problems.append(f"step {s.id}.{kind} references unknown steps {missing}")
    if problems:
        raise MapValidationError("; ".join(problems))

    cycle = _find_cycle({s.id: s.prereq for s in lmap.steps})
    if cycle:
        raise CycleError(cycle)


def topological_order(lmap: LearningMap) -> list[int]:
    """Kahn's algorithm over hard prereqs; ties broken by smallest step id,
    so the order is stable and matches the authored numbering when possible."""
    validate(lmap)
    indegree = {s.id: len(set(s.prereq)) for s in lmap.steps}
    dependents: dict[int, list[int]] = {s.id: [] for s in lmap.steps}
    for s in lmap.steps:
        for p in set(s.prereq):
            dependents[p].append(s.id)

    ready = [i for i, d in indegree.items() if d == 0]
    heapq.heapify(ready)
    order: list[int] = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for nxt in dependents[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heapq.heappush(ready, nxt)
    # validate() already rejected cycles, so every node is ordered.
    assert len(order) == len(indegree)
    return order
