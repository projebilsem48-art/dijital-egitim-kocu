"""Turkish support for foreign-language videos: subtitles, player pages, links."""

import re
from pathlib import Path

import pytest
import yaml

from koc.maps import load_map
from koc.resources import (ResourceFormatError, load_catalog, load_platforms, load_subtitles,
                           parse_catalog, parse_vtt, subtitle_path)
from koc.site import build_site, player_page, render_player

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def lmap():
    return load_map(ROOT / "data" / "maps" / "black_holes.yaml")


@pytest.fixture(scope="module")
def catalog():
    return load_catalog("black_holes")


@pytest.fixture(scope="module")
def site(tmp_path_factory, lmap):
    out = tmp_path_factory.mktemp("site")
    build_site(lmap, out)
    return out


def _video(**over):
    base = {"id": "v", "kind": "video", "format": "video", "title": "t", "publisher": "nasa",
            "url": "https://science.nasa.gov/x", "language": "en", "level": "sezgisel",
            "steps": {1: 3}, "license": "l", "note": "n", "turkish": "none"}
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


# --- data ------------------------------------------------------------------------


def test_every_foreign_video_says_how_to_watch_in_turkish(catalog):
    for r in catalog.resources:
        if r.kind == "video":
            assert r.turkish in ("subtitles", "no_speech", "publisher", "none"), r.id
        if r.turkish == "publisher":
            assert r.turkish_url.startswith("https://tr."), r.id


def test_every_subtitled_video_has_a_valid_turkish_file(catalog):
    subs = load_subtitles(catalog)
    wanted = {r.id for r in catalog.resources if r.turkish == "subtitles"}
    assert set(subs) == wanted and len(wanted) >= 5
    for rid, cues in subs.items():
        text = subtitle_path(rid).read_text("utf-8")
        assert "resmî olmayan" in text, rid  # every file says it is our unofficial translation
        assert len(cues) >= 5, rid
        assert all(c.text for c in cues), rid
        # Turkish text, not left-over English narration
        joined = " ".join(c.text for c in cues).lower()
        assert re.search(r"[çğıöşü]", joined), rid
        assert " the " not in f" {joined} ", rid


def test_no_stray_subtitle_files(catalog):
    wanted = {subtitle_path(r.id).name for r in catalog.resources if r.turkish == "subtitles"}
    assert {p.name for p in subtitle_path("x").parent.glob("*.vtt")} == wanted


def test_parse_vtt():
    cues = parse_vtt("WEBVTT\n\nNOTE x\n\n00:00:01.000 --> 00:00:02.500\nmerhaba\ndünya\n")
    assert len(cues) == 1 and cues[0].text == "merhaba\ndünya"
    for bad, msg in [
        ("00:00:01.000 --> 00:00:02.000\na", "WEBVTT"),
        ("WEBVTT\n\n00:00:02.000 --> 00:00:01.000\na", "bitiş"),
        ("WEBVTT\n\n00:00:05.000 --> 00:00:06.000\na\n\n00:00:01.000 --> 00:00:02.000\nb", "sıra"),
        ("WEBVTT\n\n1:00 --> 2:00\na", "geçersiz"),
        ("WEBVTT\n\nNOTE only", "hiç"),
    ]:
        with pytest.raises(ResourceFormatError, match=msg):
            parse_vtt(bad)


@pytest.mark.parametrize("over, msg", [
    ({"turkish": None}, "turkish"),
    ({"turkish": "dubbed"}, "turkish"),
    ({"turkish": "subtitles", "video_file": "https://svs.gsfc.nasa.gov/a.mp4"}, "captions_en"),
    ({"turkish": "no_speech", "video_file": "https://svs.gsfc.nasa.gov/a.mp4"}, "turkish_note"),
    ({"turkish": "publisher"}, "turkish_url"),
    # the video file must come from the publisher's own server
    ({"turkish": "no_speech", "turkish_note": "n", "video_file": "https://cdn.example.com/a.mp4"},
     "video_file"),
    ({"turkish": "no_speech", "turkish_note": "n", "video_file": "http://svs.gsfc.nasa.gov/a.mp4"},
     "video_file"),
])
def test_bad_turkish_fields_are_rejected(over, msg):
    with pytest.raises(ResourceFormatError, match=msg):
        parse_catalog({"resources": [_video(**over)]}, load_platforms())


def test_turkish_fields_only_on_videos():
    text = _video(kind="text", format="article", turkish=None, turkish_note="x")
    with pytest.raises(ResourceFormatError, match="yalnızca videolarda"):
        parse_catalog({"resources": [text]}, load_platforms())


def test_missing_subtitle_file_is_an_error(tmp_path):
    cat = parse_catalog({"resources": [_video(
        turkish="subtitles", video_file="https://svs.gsfc.nasa.gov/a.mp4",
        captions_en="https://svs.gsfc.nasa.gov/a.srt")]}, load_platforms())
    with pytest.raises(ResourceFormatError, match="altyazı dosyası yok"):
        load_subtitles(cat, tmp_path)


# --- site --------------------------------------------------------------------------


def test_player_pages_are_built(site, catalog):
    players = {r.id for r in catalog.resources if r.has_player}
    assert {p.name for p in site.glob("izle-*.html")} == {f"izle-{i}.html" for i in players}
    subs = {r.id for r in catalog.resources if r.turkish == "subtitles"}
    assert {p.name for p in (site / "altyazi").glob("*.vtt")} == {f"{i}.tr.vtt" for i in subs}


def test_player_page_plays_only_the_publishers_file(site, catalog):
    plats = load_platforms()
    for r in catalog.resources:
        if not r.has_player:
            continue
        html = (site / player_page(r)).read_text("utf-8")
        videos = re.findall(r"<video\b[^>]*>", html)
        assert len(videos) == 1, r.id
        tag = videos[0]
        assert 'preload="none"' in tag and "autoplay" not in tag, r.id
        src = re.search(r'src="([^"]+)"', tag).group(1).replace("&amp;", "&")
        host = src.split("/")[2]
        assert src.startswith("https://") and any(
            host == d or host.endswith("." + d) for d in plats[r.publisher].domains), src
        # no third-party frames, scripts or images
        for bad in ("<iframe", "<embed", "<object", "<img", "<audio"):
            assert bad not in html.lower(), (r.id, bad)
        assert "<script" not in html.replace('<script type="application/json" id="map-data">', "") \
            .replace('<script src="assets/app.js" defer>', "")
        tracks = re.findall(r'<track\b[^>]*src="([^"]+)"', html)
        if r.turkish == "subtitles":
            assert tracks == [f"altyazi/{r.id}.tr.vtt"], r.id
            assert (site / tracks[0]).is_file()
            assert 'srclang="tr"' in html and "default" in html
            assert "resmî olmayan" in html
        else:
            assert tracks == [] and "Türkçe açıklama" in html, r.id
        if r.update_note:
            assert "Güncelleme:" in html, r.id


def test_player_pages_link_back_to_their_step(site, catalog):
    for r in catalog.resources:
        if r.has_player:
            html = (site / player_page(r)).read_text("utf-8")
            best = max(r.steps, key=lambda i: (r.steps[i], -i))
            assert f'href="index.html#adim-{best}"' in html, r.id


def test_recommendations_offer_turkish(site):
    html = (site / "index.html").read_text("utf-8")
    assert "Türkçe altyazılı izle" in html
    assert "Khan Academy Türkçe&#x27;de izle" in html or "Khan Academy Türkçe'de izle" in html
    for href in set(re.findall(r'href="(izle-[^"]+)"', html)):
        assert (site / href).is_file(), href


def test_render_player_requires_a_file(lmap, catalog):
    r = next(r for r in catalog.resources if r.kind == "video" and not r.has_player)
    with pytest.raises(ValueError):
        render_player(lmap, r, catalog)
