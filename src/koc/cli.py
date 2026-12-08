"""Command-line interface. User-facing text is Turkish."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from koc.maps import CycleError, MapValidationError, load_map, topological_order
from koc.maps.model import MapFormatError


def _cmd_order(args: argparse.Namespace) -> int:
    try:
        lmap = load_map(args.map, maps_dir=args.maps_dir)
        order = topological_order(lmap)
    except FileNotFoundError as e:
        print(f"Hata: harita dosyası bulunamadı: {e.filename}", file=sys.stderr)
        return 2
    except CycleError as e:
        path = " -> ".join(map(str, e.cycle))
        print(f"Hata: önkoşul grafında döngü var: {path}", file=sys.stderr)
        return 1
    except (MapFormatError, MapValidationError, yaml.YAMLError) as e:
        print(f"Hata: harita geçersiz: {e}", file=sys.stderr)
        return 1

    if args.ids_only:
        print(" ".join(map(str, order)))
        return 0

    print(f"{lmap.title} — öğrenme sırası ({len(order)} adım)")
    for pos, sid in enumerate(order, 1):
        s = lmap.step(sid)
        level = f" [{s.level}]" if s.level else ""
        prereq = ", ".join(map(str, s.prereq)) or "—"
        line = f"{pos:>2}. Adım {s.id}: {s.title}{level}  (önkoşul: {prereq}"
        if s.recommended:
            line += f"; önerilen: {', '.join(map(str, s.recommended))}"
        print(line + ")")
    return 0


def _cmd_site(args: argparse.Namespace) -> int:
    from koc.curricula import CurriculumFormatError
    from koc.site import build_site

    try:
        lmap = load_map(args.map, maps_dir=args.maps_dir)
        index = build_site(lmap, args.out)
    except CurriculumFormatError as e:
        print(f"Hata: öğretim programı dosyası geçersiz: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Hata: harita dosyası bulunamadı: {e.filename}", file=sys.stderr)
        return 2
    except CycleError as e:
        path = " -> ".join(map(str, e.cycle))
        print(f"Hata: önkoşul grafında döngü var: {path}", file=sys.stderr)
        return 1
    except (MapFormatError, MapValidationError, yaml.YAMLError) as e:
        print(f"Hata: harita geçersiz: {e}", file=sys.stderr)
        return 1
    print(f"Site üretildi: {index}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="koc", description="Dijital Eğitim Koçu")
    sub = parser.add_subparsers(dest="command", required=True)

    p_order = sub.add_parser(
        "order",
        help="Haritayı doğrula ve adımların topolojik sırasını yazdır",
    )
    p_order.add_argument("--map", default="black_holes",
                         help="harita adı (data/maps/<ad>.yaml) veya YAML yolu")
    p_order.add_argument("--maps-dir", type=Path, default=None,
                         help="harita dizini (varsayılan: data/maps)")
    p_order.add_argument("--ids-only", action="store_true",
                         help="yalnızca adım numaralarını yazdır")
    p_order.set_defaults(func=_cmd_order)

    p_site = sub.add_parser("site", help="GitHub Pages için statik site üret")
    p_site.add_argument("--map", default="black_holes",
                        help="harita adı (data/maps/<ad>.yaml) veya YAML yolu")
    p_site.add_argument("--maps-dir", type=Path, default=None,
                        help="harita dizini (varsayılan: data/maps)")
    p_site.add_argument("--out", type=Path, default=Path("_site"),
                        help="çıktı dizini (varsayılan: _site)")
    p_site.set_defaults(func=_cmd_site)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
