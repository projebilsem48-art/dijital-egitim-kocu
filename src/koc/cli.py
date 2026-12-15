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
    from koc.resources import ResourceFormatError
    from koc.site import build_site

    try:
        lmap = load_map(args.map, maps_dir=args.maps_dir)
        index = build_site(lmap, args.out)
    except CurriculumFormatError as e:
        print(f"Hata: öğretim programı dosyası geçersiz: {e}", file=sys.stderr)
        return 1
    except ResourceFormatError as e:
        print(f"Hata: kaynak havuzu geçersiz: {e}", file=sys.stderr)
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


KIND_LABELS = {"video": "Videolar", "text": "Yazılı kaynaklar"}
LEVEL_LABELS = {"sezgisel": "formülsüz", "formüllü": "formüllü", "ileri": "ileri düzey"}


def _cmd_recommend(args: argparse.Namespace) -> int:
    from koc.rank.scorer import SIGNAL_LABELS, load_config, recommend
    from koc.resources import ResourceFormatError, load_catalog, validate_resources

    try:
        lmap = load_map(args.map, maps_dir=args.maps_dir)
        catalog = load_catalog(lmap.id)
        validate_resources(lmap, catalog)
        step = lmap.step(args.step)
    except FileNotFoundError as e:
        print(f"Hata: dosya bulunamadı: {e.filename}", file=sys.stderr)
        return 2
    except KeyError:
        print(f"Hata: haritada {args.step} numaralı adım yok", file=sys.stderr)
        return 1
    except (ResourceFormatError, MapFormatError, MapValidationError, yaml.YAMLError) as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 1
    config = load_config()
    print(f"Adım {step.id}: {step.title}")
    for kind in ("video", "text"):
        recs = recommend(step, catalog, kind, config)
        print(f"\n{KIND_LABELS[kind]} ({len(recs)})")
        if not recs:
            print("  Bu adım için uygun kaynak bulunamadı.")
        for n, rec in enumerate(recs, 1):
            r = rec.resource
            plat = catalog.platform(r)
            print(f"  {n}. {r.title} — {plat.name} [{r.language}, {LEVEL_LABELS[r.level]}]"
                  f"  puan {rec.score:.2f}")
            print(f"     {r.url or 'basılı kitap'}")
            if args.why:
                for key, part in rec.contributions.items():
                    print(f"       {SIGNAL_LABELS[key]}: {getattr(rec.features, key):.2f}"
                          f" × ağırlık = {part:.3f}")
                if not rec.features.popularity_known:
                    print("       (popülerlik verisi yok: nötr 0,5 kullanıldı)")
                if rec.repeats:
                    print(f"       (aynı yayıncıdan önceki {rec.repeats} öneri: çeşitlilik indirimi)")
    return 0


def _cmd_popularity(args: argparse.Namespace) -> int:
    import json

    from koc.resources import load_catalog, popularity_path
    from koc.sources.openalex import snapshot

    catalog = load_catalog(args.map)
    data = snapshot(list(catalog.resources), refresh=args.refresh)
    path = popularity_path(args.map)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    print(f"{len(data)} kaynağın atıf verisi yazıldı: {path}")
    return 0


def _cmd_kgi_template(args: argparse.Namespace) -> int:
    from koc.eval.kgi import form_items, write_template
    from koc.resources import load_catalog

    lmap = load_map(args.map, maps_dir=args.maps_dir)
    items = form_items(lmap, load_catalog(lmap.id))
    if args.out.exists() and not args.force:
        print(f"Hata: {args.out} zaten var; üzerine yazmak için --force kullanın", file=sys.stderr)
        return 1
    write_template(args.out, items, args.experts)
    print(f"{len(items)} maddelik şablon yazıldı ({args.experts} uzman sütunu): {args.out}")
    print("Her uzmanın puanını (4, 3, 2 ya da 1) kendi sütununa girin.")
    return 0


def _cmd_kgi_report(args: argparse.Namespace) -> int:
    from koc.eval.kgi import ResponseFormatError, fmt, load_report, render_markdown

    try:
        report = load_report(args.file, args.threshold)
    except FileNotFoundError:
        print(f"Hata: dosya bulunamadı: {args.file}", file=sys.stderr)
        return 2
    except (ResponseFormatError, ValueError) as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 1
    text = render_markdown(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Rapor yazıldı: {args.out}")
        print(f"Genel KGİ: {fmt(report.overall_kgi)} · düzeltilecek madde: "
              f"{len(report.to_revise)} / {len(report.items)}")
    else:
        print(text)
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

    p_rec = sub.add_parser("recommend", help="Bir adım için 3 video ve 3 yazılı kaynak öner")
    p_rec.add_argument("--map", default="black_holes",
                       help="harita adı (data/maps/<ad>.yaml) veya YAML yolu")
    p_rec.add_argument("--maps-dir", type=Path, default=None,
                       help="harita dizini (varsayılan: data/maps)")
    p_rec.add_argument("--step", type=int, required=True, help="adım numarası")
    p_rec.add_argument("--why", action="store_true",
                       help="her öneri için sinyal dökümünü göster (neden bu kaynak?)")
    p_rec.set_defaults(func=_cmd_recommend)

    p_pop = sub.add_parser("popularity",
                           help="Yazılı kaynakların atıf verisini OpenAlex'ten güncelle (ağ gerekir)")
    p_pop.add_argument("--map", default="black_holes", help="harita kimliği")
    p_pop.add_argument("--refresh", action="store_true", help="önbelleği yok say")
    p_pop.set_defaults(func=_cmd_popularity)

    p_kgi = sub.add_parser("kgi", help="Uzman görüşü: Davis tekniğiyle kapsam geçerlik indeksi")
    kgi_sub = p_kgi.add_subparsers(dest="kgi_command", required=True)
    p_tpl = kgi_sub.add_parser("template", help="Uzman puanları için boş CSV şablonu üret")
    p_tpl.add_argument("--map", default="black_holes", help="harita adı")
    p_tpl.add_argument("--maps-dir", type=Path, default=None, help=argparse.SUPPRESS)
    p_tpl.add_argument("--experts", type=int, default=3, help="uzman sayısı (varsayılan: 3)")
    p_tpl.add_argument("--out", type=Path, default=Path("data/gold/uzman_yanitlari.csv"),
                       help="çıktı dosyası (varsayılan: data/gold/uzman_yanitlari.csv)")
    p_tpl.add_argument("--force", action="store_true", help="var olan dosyanın üzerine yaz")
    p_tpl.set_defaults(func=_cmd_kgi_template)
    p_rep = kgi_sub.add_parser("report", help="Doldurulmuş CSV'den KGİ raporu üret")
    p_rep.add_argument("file", type=Path, help="uzman puanlarının olduğu CSV")
    p_rep.add_argument("--threshold", type=float, default=0.80,
                       help="madde KGİ eşiği (varsayılan: 0.80, Davis 1992)")
    p_rep.add_argument("--out", type=Path, default=None,
                       help="raporu Markdown dosyasına yaz (verilmezse ekrana yazar)")
    p_rep.set_defaults(func=_cmd_kgi_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
