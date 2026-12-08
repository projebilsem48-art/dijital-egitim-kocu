from pathlib import Path

import pytest

from koc.curricula import (CurriculumFormatError, load_curricula, parse_curriculum, resolve,
                           validate_official)
from koc.maps import MapValidationError, load_map
from koc.maps.model import parse_map

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def curricula():
    return load_curricula(REPO / "data" / "curricula")


@pytest.fixture(scope="module")
def lmap():
    return load_map(REPO / "data" / "maps" / "black_holes.yaml")


def _doc(**over):
    raw = {
        "id": "x", "short": "X", "country": "TR", "country_name": "Türkiye", "issuer": "MEB",
        "title": "T", "year": 2026, "url": "https://example.gov.tr/p.pdf",
        "retrieved": "2026-12-08", "status": "current", "license": "L", "language": "tr",
        "items": [{"code": "A.1", "text": "metin", "page": 3}],
    }
    raw.update(over)
    return raw


def test_real_curricula_load(curricula):
    assert set(curricula) == {
        "tr-meb-aub-2026", "tr-meb-aub-2010", "gb-eng-dfe-gcse-science",
        "gb-eng-dfe-gcse-astronomy", "us-ngss",
    }
    assert {c.country for c in curricula.values()} == {"TR", "GB-ENG", "US"}


def test_every_document_has_license_and_https_url(curricula):
    for c in curricula.values():
        assert c.license.strip()
        assert c.url.startswith("https://")


def test_map_references_resolve(lmap, curricula):
    validate_official(lmap, curricula)


def test_core_steps_rest_on_a_current_official_program(lmap, curricula):
    for sid in (1, 2, 3, 4):
        refs = [resolve(r, curricula)[0] for r in lmap.step(sid).official]
        assert any(c.status == "current" for c in refs), sid


def test_steps_without_official_basis_say_so(lmap):
    for s in lmap.steps:
        if not s.official:
            assert s.beyond_official


def test_unknown_reference_rejected(curricula):
    m = parse_map({"steps": [{"id": 1, "title": "a", "official": ["us-ngss:HS-XX-9"]}]})
    with pytest.raises(MapValidationError, match="unknown curriculum reference"):
        validate_official(m, curricula)


def test_step_without_reference_or_note_rejected(curricula):
    m = parse_map({"steps": [{"id": 1, "title": "a"}]})
    with pytest.raises(MapValidationError, match="beyond_official"):
        validate_official(m, curricula)


def test_item_url_points_at_pdf_page():
    c = parse_curriculum(_doc())
    assert c.item_url(c.item("A.1")) == "https://example.gov.tr/p.pdf#page=3"


@pytest.mark.parametrize("over", [
    {"url": "http://example.gov.tr/p.pdf"},
    {"status": "draft"},
    {"license": ""},
    {"items": []},
    {"items": [{"code": "A", "text": "t"}, {"code": "A", "text": "u"}]},
    {"items": [{"code": "A", "text": "t", "page": 0}]},
    {"language": "en", "items": [{"code": "A", "text": "t"}]},  # missing Turkish translation
])
def test_bad_curriculum_rejected(over):
    with pytest.raises(CurriculumFormatError):
        parse_curriculum(_doc(**over))


def test_missing_field_rejected():
    raw = _doc()
    del raw["license"]
    with pytest.raises(CurriculumFormatError, match="license"):
        parse_curriculum(raw)
