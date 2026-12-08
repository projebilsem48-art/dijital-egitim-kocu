from koc.cli import main


def test_order_prints_steps(capsys):
    assert main(["order", "--map", "black_holes"]) == 0
    out = capsys.readouterr().out
    assert "Kara delikler" in out
    assert "Adım 1: Kütle çekimi ve kaçış hızı" in out
    assert out.index("Adım 4:") < out.index("Adım 5:")


def test_order_ids_only(capsys):
    assert main(["order", "--ids-only"]) == 0
    assert capsys.readouterr().out.strip() == "1 2 3 4 5 6 7"


def test_order_cycle_exit_code(tmp_path, capsys):
    p = tmp_path / "cyc.yaml"
    p.write_text(
        "steps:\n"
        "  - {id: 1, title: a, prereq: [2]}\n"
        "  - {id: 2, title: b, prereq: [1]}\n",
        encoding="utf-8",
    )
    assert main(["order", "--map", str(p)]) == 1
    err = capsys.readouterr().err
    assert "döngü" in err and "1 -> 2 -> 1" in err


def test_order_missing_map(capsys):
    assert main(["order", "--map", "yok_boyle_harita"]) == 2
