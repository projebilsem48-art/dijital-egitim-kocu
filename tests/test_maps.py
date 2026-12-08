from pathlib import Path

import pytest

from koc.maps import CycleError, MapValidationError, load_map, topological_order, validate
from koc.maps.model import MapFormatError, parse_map

REPO = Path(__file__).resolve().parents[1]
BLACK_HOLES = REPO / "data" / "maps" / "black_holes.yaml"


def _map(steps):
    return parse_map({"map": {"id": "t", "title": "T"}, "steps": steps})


def _is_valid_order(lmap, order):
    pos = {sid: i for i, sid in enumerate(order)}
    return sorted(order) == sorted(s.id for s in lmap.steps) and all(
        pos[p] < pos[s.id] for s in lmap.steps for p in s.prereq
    )


# --- the pilot map ---------------------------------------------------------

def test_black_holes_map_is_acyclic_and_ordered():
    lmap = load_map(BLACK_HOLES)
    validate(lmap)
    order = topological_order(lmap)
    assert _is_valid_order(lmap, order)
    assert order == [1, 2, 3, 4, 5, 6, 7]


def test_black_holes_map_core_and_deepening_levels():
    lmap = load_map(BLACK_HOLES)
    assert len(lmap.steps) == 7
    assert [s.id for s in lmap.steps if s.level is None] == [1, 2, 3, 4]
    assert {s.level for s in lmap.steps if s.id >= 5} == {"16-18"}


def test_black_holes_soft_prereq_respected_by_order():
    lmap = load_map(BLACK_HOLES)
    order = topological_order(lmap)
    assert lmap.step(6).recommended == (5,)
    assert order.index(5) < order.index(6)


def test_load_by_name():
    assert load_map("black_holes").id == "black_holes"


# --- cycle detection --------------------------------------------------------

def test_two_node_cycle():
    lmap = _map([
        {"id": 1, "title": "a", "prereq": [2]},
        {"id": 2, "title": "b", "prereq": [1]},
    ])
    with pytest.raises(CycleError) as exc:
        topological_order(lmap)
    assert exc.value.cycle[0] == exc.value.cycle[-1]
    assert set(exc.value.cycle) == {1, 2}


def test_longer_cycle_reports_path():
    lmap = _map([
        {"id": 1, "title": "a", "prereq": []},
        {"id": 2, "title": "b", "prereq": [1, 4]},
        {"id": 3, "title": "c", "prereq": [2]},
        {"id": 4, "title": "d", "prereq": [3]},
    ])
    with pytest.raises(CycleError) as exc:
        validate(lmap)
    cyc = exc.value.cycle
    assert cyc[0] == cyc[-1] and set(cyc) == {2, 3, 4}
    # each consecutive pair is a real prereq edge
    for a, b in zip(cyc, cyc[1:]):
        assert b in lmap.step(a).prereq


def test_pilot_map_with_injected_cycle_fails():
    raw = [
        {"id": s.id, "title": s.title, "prereq": list(s.prereq)}
        for s in load_map(BLACK_HOLES).steps
    ]
    raw[0]["prereq"] = [7]  # 1 depends on 7, which (transitively) depends on 1
    with pytest.raises(CycleError):
        validate(_map(raw))


def test_self_loop_rejected():
    with pytest.raises(MapValidationError, match="itself"):
        validate(_map([{"id": 1, "title": "a", "prereq": [1]}]))


# --- other validation -------------------------------------------------------

def test_unknown_prereq_rejected():
    with pytest.raises(MapValidationError, match="unknown"):
        validate(_map([{"id": 1, "title": "a", "prereq": [9]}]))


def test_unknown_recommended_rejected():
    with pytest.raises(MapValidationError, match="recommended"):
        validate(_map([{"id": 1, "title": "a", "recommended": [9]}]))


def test_duplicate_ids_rejected():
    with pytest.raises(MapValidationError, match="duplicate"):
        validate(_map([{"id": 1, "title": "a"}, {"id": 1, "title": "b"}]))


@pytest.mark.parametrize("bad", [
    {"steps": []},
    {"steps": [{"title": "no id"}]},
    {"steps": [{"id": 1}]},
    {"steps": [{"id": 1, "title": "a", "prereq": "2"}]},
])
def test_malformed_files_rejected(bad):
    with pytest.raises(MapFormatError):
        parse_map(bad)


def test_tie_break_is_by_id():
    lmap = _map([
        {"id": 3, "title": "c"},
        {"id": 1, "title": "a"},
        {"id": 2, "title": "b", "prereq": [3]},
    ])
    assert topological_order(lmap) == [1, 3, 2]
