"""Davis-technique content validity index (KGİ) for the expert opinion form."""

from pathlib import Path

import pytest

from koc.cli import main
from koc.eval.kgi import (THRESHOLD, ResponseFormatError, fmt, form_items, load_report,
                          read_responses, render_markdown, score, write_template)
from koc.maps import load_map
from koc.resources import load_catalog

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def items():
    lmap = load_map(ROOT / "data" / "maps" / "black_holes.yaml")
    return form_items(lmap, load_catalog("black_holes"))


def _csv(*rows, header="Madde;Metin;Uzman 1;Uzman 2;Uzman 3"):
    return "\n".join([header, *rows]) + "\n"


def test_form_items_match_the_form(items):
    counts = {}
    for it in items:
        counts[it.section] = counts.get(it.section, 0) + 1
    assert counts == {"B": 9, "C": 14, "D": 4, "E": 5, "F": 6, "G": 4}
    ids = [it.id for it in items]
    assert len(ids) == len(set(ids)) == 42
    by_id = {it.id: it for it in items}
    assert by_id["B1"].step == 1 and by_id["B7"].step == 7
    assert by_id["B9"].text.startswith("Seviye belirleme")
    # two C items per step (videos, then readings), each naming the three resources it covers
    assert [it.step for it in items if it.section == "C"] == [s for s in range(1, 8) for _ in (0, 1)]
    assert all(len(it.resources) == 3 for it in items if it.section == "C")
    assert by_id["C1"].text.startswith("Adım 1 videolar:") and "v-khan-newton" in by_id["C1"].resources
    assert by_id["C2"].text.startswith("Adım 1 okumalar:")


def test_template_round_trip(tmp_path, items):
    path = write_template(tmp_path / "t.csv", items, experts=4)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM: Excel opens Turkish text correctly
    experts, rows = read_responses(path.read_text(encoding="utf-8-sig"))
    assert experts == ("Uzman 1", "Uzman 2", "Uzman 3", "Uzman 4")
    assert [r[0] for r in rows] == [it.id for it in items]
    report = score(experts, rows)
    assert report.overall_kgi is None and report.to_revise == []


def test_item_kgi_and_threshold():
    experts, rows = read_responses(_csv(
        "B1;a;4;4;3",       # 3/3 = 1.00 kept
        "B2;b;4;3;2",       # 2/3 = 0.67 revise
        "C1;c;1;2;2",       # 0/3 = 0.00 revise
        "D1;d;4;;3",        # 2/2 = 1.00 kept (blank cell is not a rating)
        "E1;e;;;",          # unrated
    ))
    report = score(experts, rows)
    res = {r.id: r for r in report.items}
    assert res["B1"].kgi == 1 and res["B1"].kept
    assert res["B2"].kgi == pytest.approx(2 / 3) and not res["B2"].kept
    assert res["C1"].kgi == 0 and not res["C1"].kept
    assert (res["D1"].n, res["D1"].agree, res["D1"].kept) == (2, 2, True)
    assert res["E1"].kgi is None and not res["E1"].kept
    assert [r.id for r in report.to_revise] == ["B2", "C1"]
    assert report.section_kgi("B") == pytest.approx((1 + 2 / 3) / 2)
    assert report.overall_kgi == pytest.approx((1 + 2 / 3 + 0 + 1) / 4)


def test_exactly_at_threshold_is_kept():
    experts, rows = read_responses(_csv(
        "B1;a;4;4;4;4;2", header="Madde;Metin;Uzman 1;Uzman 2;Uzman 3;Uzman 4;Uzman 5"))
    (r,) = score(experts, rows).items
    assert r.kgi == pytest.approx(THRESHOLD) and r.kept


def test_comma_and_tab_separated_files_are_accepted():
    for d in (",", "\t"):
        experts, rows = read_responses(
            f"Madde{d}Uzman A{d}Uzman B\nb1{d}4{d}3\n")
        assert experts == ("Uzman A", "Uzman B") and rows[0][0] == "B1"


@pytest.mark.parametrize("text, msg", [
    ("", "boş"),
    ("Metin;Uzman 1\nx;4\n", "Madde"),
    ("Madde;Metin\nB1;x\n", "uzman sütunu"),
    (_csv("B1;a;5;4;4"), "1, 2, 3 ya da 4"),
    (_csv("B1;a;iyi;4;4"), "1, 2, 3 ya da 4"),
    (_csv("B1;a;4;4;4", "B1;a;4;4;4"), "iki kez"),
    (_csv("Z1;a;4;4;4"), "geçersiz madde"),
    (_csv("B;a;4;4;4"), "geçersiz madde"),
    ("Madde;Uzman 1\n\n", "hiç madde"),
])
def test_bad_files_are_rejected(text, msg):
    with pytest.raises(ResponseFormatError, match=msg):
        read_responses(text)


def test_error_names_the_row():
    with pytest.raises(ResponseFormatError, match="satır 3, B2, Uzman 2"):
        read_responses(_csv("B1;a;4;4;4", "B2;b;4;7;4"))


def test_threshold_must_be_a_proportion():
    experts, rows = read_responses(_csv("B1;a;4;4;4"))
    with pytest.raises(ValueError):
        score(experts, rows, threshold=80)


def test_markdown_report():
    experts, rows = read_responses(_csv("B1;Adım 1;4;4;3", "C1;Video: x;4;2;1", "E1;e;4;;"))
    md = render_markdown(score(experts, rows))
    assert "Genel KGİ (madde ortalaması): 0,78" in md
    assert "| C1 | Video: x | 1/3 | 0,33 |" in md
    assert "boş bıraktığı maddeler" in md and "E1" in md
    assert "| B1 | 4 | 4 | 3 | 1,00 | korunur |" in md
    assert "Davis, L. L. (1992)" in md
    assert fmt(None) == "—" and fmt(0.8) == "0,80"


def test_cli_template_and_report(tmp_path, capsys):
    tpl = tmp_path / "gold" / "u.csv"
    assert main(["kgi", "template", "--out", str(tpl), "--experts", "2"]) == 0
    assert "42 maddelik" in capsys.readouterr().out
    # refuses to overwrite a sheet that may already hold ratings
    assert main(["kgi", "template", "--out", str(tpl)]) == 1
    assert "--force" in capsys.readouterr().err

    text = tpl.read_text(encoding="utf-8-sig").replace(";;\n", ";4;3\n", 1)
    tpl.write_text(text, encoding="utf-8-sig")
    out = tmp_path / "rapor.md"
    assert main(["kgi", "report", str(tpl), "--out", str(out)]) == 0
    assert "Genel KGİ: 1,00" in capsys.readouterr().out
    assert load_report(tpl).items[0].kgi == 1
    assert "| B1 | 4 | 3 | 1,00 | korunur |" in out.read_text(encoding="utf-8")


def test_cli_report_errors(tmp_path, capsys):
    assert main(["kgi", "report", str(tmp_path / "yok.csv")]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text(_csv("B1;a;9;4;4"), encoding="utf-8")
    assert main(["kgi", "report", str(bad)]) == 1
    assert "satır 2" in capsys.readouterr().err
