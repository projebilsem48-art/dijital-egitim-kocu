import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from koc.cli import main
from koc.maps import load_map
from koc.maps.model import MapFormatError, parse_map
from koc.site import build_site, depths, map_json, reduced_edges, render_home, render_register

BLACK_HOLES = Path(__file__).resolve().parents[1] / "data" / "maps" / "black_holes.yaml"


@pytest.fixture(scope="module")
def lmap():
    return load_map(BLACK_HOLES)


@pytest.fixture(scope="module")
def site(tmp_path_factory, lmap):
    out = tmp_path_factory.mktemp("site")
    build_site(lmap, out)
    return out


def test_depths(lmap):
    assert depths(lmap) == {1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 4, 7: 5}


def test_reduced_edges_drop_transitive_prereqs(lmap):
    assert reduced_edges(lmap) == [
        (1, 2), (2, 3), (3, 4), (4, 5), (4, 6), (5, 7), (6, 7),
    ]


def test_build_outputs(site):
    for rel in ["index.html", "kayit.html", "assets/style.css", "assets/app.js", ".nojekyll"]:
        assert (site / rel).is_file(), rel


def test_home_has_every_step_in_order(lmap):
    html = render_home(lmap)
    ids = re.findall(r'<li class="step[^"]*" id="adim-(\d+)"', html)
    assert ids == ["1", "2", "3", "4", "5", "6", "7"]
    for s in lmap.steps:
        assert f'href="#adim-{s.id}"' in html
        assert f'data-toggle="{s.id}"' in html


def test_register_has_questions_and_fields(lmap):
    html = render_register(lmap)
    assert 'name="nickname"' in html and 'maxlength="20"' in html
    assert len(re.findall(r'name="age" value="1[4-8]"', html)) == 5
    for s in lmap.steps:
        if s.placement:
            # options + "Emin değilim"
            assert len(re.findall(rf'name="q-{s.id}"', html)) == len(s.placement.options) + 1
    # no field asks for real-world identity
    for banned in ("email", "password", "e-posta\"", "type=\"tel\""):
        assert banned not in html.lower()


@pytest.mark.parametrize("name", ["index.html", "kayit.html"])
def test_pages_only_reference_local_files(site, name):
    html = (site / name).read_text(encoding="utf-8")
    for ref in re.findall(r'(?:href|src)="([^"]*)"', html):
        assert "//" not in ref and not ref.startswith(("http", "data:")), ref
        target = ref.split("#")[0]
        if target:
            assert (site / target).is_file(), ref


@pytest.mark.parametrize("name", ["index.html", "kayit.html"])
def test_pages_are_well_formed(site, name):
    void = {"meta", "link", "br", "img", "input", "hr", "path", "circle", "rect",
            "ellipse", "stop"}

    class Checker(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack = []

        def handle_starttag(self, tag, attrs):
            if tag not in void:
                self.stack.append(tag)

        def handle_startendtag(self, tag, attrs):
            pass

        def handle_endtag(self, tag):
            if tag in void:
                return
            assert self.stack and self.stack[-1] == tag, (tag, self.stack[-5:])
            self.stack.pop()

    c = Checker()
    c.feed((site / name).read_text(encoding="utf-8"))
    assert c.stack == []


def test_map_json_is_embeddable(lmap):
    raw = map_json(lmap)
    assert "<" not in raw and ">" not in raw
    data = json.loads(raw)
    assert data["order"] == [1, 2, 3, 4, 5, 6, 7]
    assert {s["id"]: s["placement"]["answer"] for s in data["steps"] if s["placement"]} == {
        1: 1, 2: 2, 3: 0, 4: 2,
    }


def test_user_text_is_escaped():
    lmap = parse_map({"map": {"title": "<b>X</b>"},
                      "steps": [{"id": 1, "title": "a & <i>b</i>", "goal": "<script>",
                                 "placement": {"question": "</script><x>",
                                               "options": ["<o>", "p"], "answer": 0}}]})
    for html in (render_home(lmap), render_register(lmap)):
        assert "<script>" not in html and "<i>b</i>" not in html and "<x>" not in html
    assert "a &amp; &lt;i&gt;b&lt;/i&gt;" in render_home(lmap)


@pytest.mark.parametrize("placement", [
    {"question": "q", "options": ["a"], "answer": 0},
    {"question": "q", "options": ["a", "b"], "answer": 2},
    {"question": "", "options": ["a", "b"], "answer": 0},
    {"question": "q", "options": ["a", ""], "answer": 0},
])
def test_bad_placement_rejected(placement):
    with pytest.raises(MapFormatError):
        parse_map({"steps": [{"id": 1, "title": "a", "placement": placement}]})


def test_cli_site_matches_build(tmp_path, site):
    assert main(["site", "--out", str(tmp_path)]) == 0
    for rel in ["index.html", "kayit.html", "assets/app.js"]:
        assert (tmp_path / rel).read_bytes() == (site / rel).read_bytes()
