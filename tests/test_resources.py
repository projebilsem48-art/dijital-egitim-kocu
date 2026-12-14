"""Resource pool, ethics rules, ranking, OpenAlex client and CLI: all offline."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from koc.cli import main
from koc.maps import load_map
from koc.rank.mmr import select_diverse
from koc.rank.scorer import load_config, recommend, recommend_map
from koc.resources import (ResourceFormatError, load_catalog, load_platforms, parse_catalog,
                           parse_platforms, parse_popularity, validate_resources)
from koc.site import render_home, render_sources
from koc.sources import openalex

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def lmap():
    return load_map("black_holes")


@pytest.fixture(scope="module")
def catalog():
    return load_catalog("black_holes")


@pytest.fixture(scope="module")
def config():
    return load_config()


@pytest.fixture(scope="module")
def platforms():
    return load_platforms()


def _res(**over):
    base = {"id": "x", "kind": "text", "format": "article", "title": "T", "publisher": "nasa",
            "url": "https://science.nasa.gov/x/", "language": "tr", "level": "sezgisel",
            "steps": {1: 3}, "license": "L", "note": "N"}
    base.update(over)
    return base


# --- data files --------------------------------------------------------------


def test_pool_is_valid_and_matches_map(lmap, catalog):
    validate_resources(lmap, catalog)
    assert {r.kind for r in catalog.resources} == {"video", "text"}
    assert all(r.license for r in catalog.resources)


def test_every_video_is_from_an_ad_free_nonprofit(catalog):
    for r in catalog.resources:
        if r.kind == "video":
            p = catalog.platform(r)
            assert p.nonprofit and not p.ads and p.video, r.id


def test_popularity_snapshot_matches_pool(catalog):
    raw = json.loads((ROOT / "data/resources/black_holes.popularity.json").read_text("utf-8"))
    parse_popularity(raw)
    ids = {r.id for r in catalog.resources}
    assert set(raw) <= ids
    # every resource that can be looked up has a snapshot entry
    assert {r.id for r in catalog.resources if r.doi or r.openalex} == set(raw)


def test_every_step_gets_recommendations(lmap, catalog, config):
    recs = recommend_map(lmap, catalog, config)
    for s in lmap.steps:
        for kind in ("video", "text"):
            assert 1 <= len(recs[s.id][kind]) <= 3, (s.id, kind)


# --- admission rules -----------------------------------------------------------


def test_video_from_platform_with_ads_is_rejected():
    raw = yaml.safe_load((ROOT / "config/platforms.yaml").read_text("utf-8"))
    raw["adtube"] = {"name": "AdTube", "domains": ["adtube.example"], "owner": "o", "why": "w",
                     "nonprofit": False, "ads": True, "video": True, "trust": 0.5}
    plats = parse_platforms(raw)
    video = _res(kind="video", format="video", publisher="adtube",
                 url="https://adtube.example/v/1")
    with pytest.raises(ResourceFormatError, match="video için onaylı değil"):
        parse_catalog({"resources": [video]}, plats)


@pytest.mark.parametrize("over, msg", [
    ({"license": ""}, "license"),
    ({"url": "http://science.nasa.gov/x"}, "https://"),
    ({"url": "https://example.com/x"}, "alan adında değil"),
    ({"url": None}, "url"),
    ({"publisher": "nope"}, "platforms.yaml"),
    ({"level": "kolay"}, "level"),
    ({"steps": {1: 5}}, "steps"),
    ({"kind": "video", "format": "article"}, "format"),
    ({"publisher": "nobel", "kind": "video", "format": "video",
      "url": "https://www.nobelprize.org/x"}, "video için onaylı değil"),
])
def test_bad_resources_are_rejected(platforms, over, msg):
    with pytest.raises(ResourceFormatError, match=msg):
        parse_catalog({"resources": [_res(**over)]}, platforms)


def test_doi_links_and_url_less_books_are_accepted(platforms):
    cat = parse_catalog({"resources": [
        _res(id="p", publisher="aps", format="paper", url="https://doi.org/10.1/x"),
        _res(id="b", publisher="book", format="book", url=None),
    ]}, platforms)
    assert [r.id for r in cat.resources] == ["p", "b"]


def test_duplicate_ids_and_unknown_steps(lmap, platforms):
    with pytest.raises(ResourceFormatError, match="iki kez"):
        parse_catalog({"resources": [_res(), _res()]}, platforms)
    cat = parse_catalog({"resources": [_res(steps={99: 3})]}, platforms)
    with pytest.raises(ResourceFormatError, match="olmayan adım"):
        validate_resources(lmap, cat)


# --- ranking -------------------------------------------------------------------


def test_core_steps_never_get_research_papers(lmap, catalog, config):
    for s in lmap.steps:
        if not s.level:  # 14-15 core path
            for rec in recommend(s, catalog, "text", config):
                assert rec.resource.level != "ileri", (s.id, rec.resource.id)


def test_turkish_and_popularity_break_ties(lmap, platforms, config):
    step = lmap.step(6)
    cat = parse_catalog({"resources": [
        _res(id="en", language="en", steps={6: 3}),
        _res(id="tr", language="tr", steps={6: 3}),
    ]}, platforms)
    assert [r.resource.id for r in recommend(step, cat, "text", config)][0] == "tr"
    pop = parse_popularity({"en": {"cited_by": 10, "percentile": 20, "fetched_at": "x"}})
    cat = parse_catalog({"resources": [
        _res(id="en", language="en", steps={6: 3}, publisher="aps", url="https://doi.org/1"),
        _res(id="en2", language="en", steps={6: 3}, publisher="aps", url="https://doi.org/2"),
    ]}, platforms, pop)
    recs = recommend(step, cat, "text", config)
    # low citation percentile ranks below unknown (neutral) popularity
    assert [r.resource.id for r in recs] == ["en2", "en"]


def test_scores_are_weighted_sums(lmap, catalog, config):
    for rec in recommend(lmap.step(3), catalog, "video", config):
        assert rec.score == pytest.approx(
            sum(rec.contributions.values()) * config["selection"]["same_publisher_penalty"]
            ** rec.repeats)


def test_select_diverse_prefers_new_publishers():
    items = [("a", 1.0, "x"), ("b", 0.95, "x"), ("c", 0.9, "y")]
    picked = select_diverse(items, score=lambda t: t[1], group=lambda t: t[2], k=2, penalty=0.85)
    assert [p[0][0] for p in picked] == ["a", "c"]


def test_weights_must_sum_to_one(tmp_path):
    bad = tmp_path / "r.toml"
    bad.write_text("[weights]\nrelevance = 0.9\nlevel = 0.9\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(bad)


# --- OpenAlex client -------------------------------------------------------------


def test_openalex_uses_cache_and_env_key(tmp_path, monkeypatch, catalog):
    r = next(r for r in catalog.resources if r.doi)
    calls = []

    def fake(url):
        calls.append(url)
        return {"cited_by_count": 42, "cited_by_percentile_year": {"min": 97, "max": 98}}

    monkeypatch.setenv("OPENALEX_API_KEY", "secret-key")
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    p1 = openalex.popularity_for(r, fetch=fake, cache_dir=tmp_path, now=now)
    p2 = openalex.popularity_for(r, fetch=fake, cache_dir=tmp_path, now=now)
    assert (p1.cited_by, p1.percentile, p1.fetched_at) == (42, 97, "2026-01-02")
    assert p1 == p2 and len(calls) == 1          # second call served from cache
    assert "api_key=secret-key" in calls[0]
    for f in tmp_path.iterdir():                   # the key never reaches the cache
        assert "secret-key" not in f.name and "secret-key" not in f.read_text("utf-8")


def test_openalex_skips_resources_without_ids(catalog, tmp_path):
    web = next(r for r in catalog.resources if not (r.doi or r.openalex))
    assert openalex.popularity_for(web, fetch=lambda u: 1 / 0, cache_dir=tmp_path) is None


# --- CLI and site --------------------------------------------------------------------


def test_cli_recommend(capsys):
    assert main(["recommend", "--step", "6", "--why"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Adım 6:")
    assert "Videolar (3)" in out and "Yazılı kaynaklar (3)" in out
    assert "Konuyla ilgisi" in out


def test_cli_recommend_unknown_step(capsys):
    assert main(["recommend", "--step", "99"]) == 1
    assert "99" in capsys.readouterr().err


def test_site_shows_recommendations(lmap, catalog):
    from koc.curricula import load_curricula
    curricula = load_curricula()
    home = render_home(lmap, curricula, catalog)
    assert home.count('class="recs"') == len(lmap.steps)
    assert "Neden bu kaynak?" in home
    sources = render_sources(lmap, curricula, catalog)
    assert 'id="oneriler"' in sources and "Khan Academy" in sources
