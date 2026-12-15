"""Content validity index (KGİ) for the expert opinion form, Davis technique.

Davis, L. L. (1992). Instrument review: Getting the most from a panel of
experts. Applied Nursing Research, 5(4), 194-197.

Each expert rates every form item on a 4-point scale:
    4 = appropriate, 3 = needs minor revision,
    2 = needs major revision, 1 = not appropriate.
Item KGİ = experts who chose 4 or 3 / experts who rated the item.
An item with KGİ >= 0.80 is kept; below that it is revised or removed.
A section's KGİ is the mean of its item KGİs (S-CVI/Ave).

Responses live in a CSV built from ``write_template`` (one row per item, one
column per expert). Semicolon-separated with a UTF-8 BOM so it opens directly
in Excel with Turkish settings; comma and tab are accepted when reading.
The file holds no personal data: experts are columns named "Uzman 1", "Uzman 2", ...
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from koc.maps import LearningMap, topological_order
from koc.resources import Catalog

THRESHOLD = 0.80
SCALE = {4: "Uygun", 3: "Hafifçe gözden geçirilmeli",
         2: "Ciddi olarak gözden geçirilmeli", 1: "Uygun değil"}
META = ("Madde", "Bölüm", "Adım", "Kaynak", "Metin")

SECTIONS = {
    "B": "Öğrenme haritası",
    "C": "Önerilen kaynaklar",
    "D": "Türkçe altyazı ve açıklamalar",
    "E": "Etik, gizlilik ve güvenlik",
    "F": "Kullanılabilirlik ve tasarım",
    "G": "Genel değerlendirme",
}

# Fixed items of the form (B8-B9, D, E, F, G), worded as in the form.
_B_EXTRA = [
    "Adımlar basitten karmaşığa doğru sıralanmış.",
    "Seviye belirleme soruları (adım 1-4 için birer soru) doğru ve düzeye uygun.",
]
_D = [
    "6 NASA ve ESO videosunun Türkçe altyazısı anlam ve terim bakımından doğru.",
    "Altyazılar okunabilir; dili akıcı, zamanlaması uygun.",
    "Konuşmasız 9 animasyonun Türkçe açıklamaları doğru ve anlaşılır.",
    "Eski iki videoya eklenen güncelleme notları doğru (Gaia BH1; 2018 ve 2020 GRAVITY ölçümleri).",
]
_E = [
    "Videolar yalnızca reklamsız, kâr amacı gütmeyen ya da kamu kaynaklarından geliyor; "
    "sitede reklam ve izleyici yok.",
    "Öğrenci verisi yalnızca öğrencinin cihazında kalıyor; kayıt gerçek ad, e-posta ya da "
    "telefon istemiyor.",
    "Kaynakların lisansı belirtiliyor; metinler kopyalanmıyor, bağlantı veriliyor.",
    "Önerilerin neden seçildiği ve çevirilerin resmî olmadığı açıkça gösteriliyor.",
    "İçerik, bağlantı ve görseller 14-18 yaş için uygun.",
]
_F = [
    "Öğrenme haritası ilk bakışta anlaşılıyor; öğrenci sıradaki adımı kolayca görüyor.",
    "Kayıt ve seviye belirleme kısa ve kolay.",
    "Öneriler bölümü ve \"Neden bu kaynak?\" açıklaması anlaşılır.",
    "Video oynatıcı ve Türkçe altyazı rahat kullanılıyor.",
    "Uygulama telefonda rahat kullanılıyor; yazılar okunaklı.",
    "Dil 14-18 yaşa uygun; Türkçe ve yabancı kaynak dengesi yerinde.",
]
_G = [
    "İçerik bilimsel olarak doğru.",
    "Uygulama pedagojik olarak uygun: basitten karmaşığa, yaşa uygun.",
    "Uygulama yabancı dil bilmeyen öğrenci için de erişilebilir.",
    "Uygulama özgün ve topluma yarar sağlıyor.",
]


class ResponseFormatError(ValueError):
    """The expert response file cannot be read."""


@dataclass(frozen=True)
class Item:
    id: str
    text: str
    step: int | None = None
    resources: tuple[str, ...] = ()  # C items: ids of the three resources rated together

    @property
    def section(self) -> str:
        return self.id[0]


@dataclass(frozen=True)
class ItemResult:
    id: str
    text: str
    ratings: tuple[int | None, ...]
    n: int           # experts who rated the item
    agree: int       # experts who chose 4 or 3
    kgi: float | None
    kept: bool

    @property
    def section(self) -> str:
        return self.id[0]


@dataclass(frozen=True)
class Report:
    experts: tuple[str, ...]
    items: tuple[ItemResult, ...]
    threshold: float

    def section_kgi(self, section: str) -> float | None:
        vals = [r.kgi for r in self.items if r.section == section and r.kgi is not None]
        return sum(vals) / len(vals) if vals else None

    @property
    def overall_kgi(self) -> float | None:
        vals = [r.kgi for r in self.items if r.kgi is not None]
        return sum(vals) / len(vals) if vals else None

    @property
    def to_revise(self) -> list[ItemResult]:
        return [r for r in self.items if r.kgi is not None and not r.kept]


# --- form items ---------------------------------------------------------------


def form_items(lmap: LearningMap, catalog: Catalog, config: dict | None = None) -> list[Item]:
    """Every item of the expert form, numbered exactly as in the form.

    Section C rates each step's three videos (or three readings) together, so
    there are two C items per step.
    """
    from koc.rank.scorer import load_config, recommend_map

    order = topological_order(lmap)
    items: list[Item] = []
    b = 0
    for sid in order:
        s = lmap.step(sid)
        b += 1
        items.append(Item(f"B{b}", f"Adım {s.id}. {s.title}", step=s.id))
    for text in _B_EXTRA:
        b += 1
        items.append(Item(f"B{b}", text))
    recs = recommend_map(lmap, catalog, config or load_config())
    c = 0
    for sid in order:
        for kind in ("video", "text"):
            chosen = [rec.resource for rec in recs.get(sid, {}).get(kind, [])]
            if not chosen:
                continue
            c += 1
            label = "Videolar" if kind == "video" else "Okumalar"
            items.append(Item(f"C{c}", f"Adım {sid} {label.lower()}: "
                              + " · ".join(r.title for r in chosen),
                              step=sid, resources=tuple(r.id for r in chosen)))
    for prefix, texts in (("D", _D), ("E", _E), ("F", _F), ("G", _G)):
        items.extend(Item(f"{prefix}{i}", t) for i, t in enumerate(texts, 1))
    return items


def write_template(path: Path, items: list[Item], experts: int = 3) -> Path:
    """Empty response sheet: one row per item, one column per expert."""
    if experts < 1:
        raise ValueError("en az 1 uzman sütunu gerekli")
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow([*META, *(f"Uzman {i}" for i in range(1, experts + 1))])
    for it in items:
        w.writerow([it.id, SECTIONS[it.section], it.step or "", " ".join(it.resources), it.text,
                    *([""] * experts)])
    path.write_text(buf.getvalue(), encoding="utf-8-sig")
    return path


# --- reading and scoring ------------------------------------------------------------


def _parse_rating(raw: str, where: str) -> int | None:
    v = raw.strip().upper()
    if not v:
        return None
    if v in {"1", "2", "3", "4"}:
        return int(v)
    raise ResponseFormatError(f"{where}: puan 1, 2, 3 ya da 4 olmalı, '{raw.strip()}' yazılmış")


def read_responses(text: str) -> tuple[tuple[str, ...], list[tuple[str, str, list[int | None]]]]:
    """(expert column names, [(item id, item text, ratings)]) from CSV text."""
    text = text.lstrip("﻿")
    if not text.strip():
        raise ResponseFormatError("dosya boş")
    first = text.splitlines()[0]
    delim = max(";,\t", key=first.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    header = [h.strip() for h in rows[0]]
    if "Madde" not in header:
        raise ResponseFormatError("başlık satırında 'Madde' sütunu yok")
    experts = [i for i, h in enumerate(header) if h and h not in META]
    if not experts:
        raise ResponseFormatError("hiç uzman sütunu yok ('Uzman 1', 'Uzman 2', ...)")
    col = header.index("Madde")
    text_col = header.index("Metin") if "Metin" in header else None
    out, seen = [], set()
    for n, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        row = row + [""] * (len(header) - len(row))
        item = row[col].strip().upper()
        if not item or item[0] not in SECTIONS or not item[1:].isdigit():
            raise ResponseFormatError(f"satır {n}: geçersiz madde numarası '{row[col].strip()}'")
        if item in seen:
            raise ResponseFormatError(f"satır {n}: {item} iki kez yazılmış")
        seen.add(item)
        ratings = [_parse_rating(row[i], f"satır {n}, {item}, {header[i]}") for i in experts]
        out.append((item, row[text_col].strip() if text_col is not None else "", ratings))
    if not out:
        raise ResponseFormatError("hiç madde satırı yok")
    return tuple(header[i] for i in experts), out


def score(experts: tuple[str, ...], rows: list[tuple[str, str, list[int | None]]],
          threshold: float = THRESHOLD) -> Report:
    if not 0 < threshold <= 1:
        raise ValueError("eşik 0 ile 1 arasında olmalı")
    results = []
    for item, text, ratings in rows:
        given = [r for r in ratings if r is not None]
        agree = sum(r >= 3 for r in given)
        kgi = agree / len(given) if given else None
        # compare with a small tolerance so 4/5 = 0.8 counts as meeting 0.80
        kept = kgi is not None and kgi + 1e-9 >= threshold
        results.append(ItemResult(item, text, tuple(ratings), len(given), agree, kgi, kept))
    return Report(experts, tuple(results), threshold)


def load_report(path: Path, threshold: float = THRESHOLD) -> Report:
    experts, rows = read_responses(path.read_text(encoding="utf-8-sig"))
    return score(experts, rows, threshold)


# --- output -----------------------------------------------------------------------


def fmt(x: float | None) -> str:
    """Turkish decimal comma, two places; '—' when there is no value."""
    return "—" if x is None else f"{x:.2f}".replace(".", ",")


def render_markdown(report: Report) -> str:
    t = report.threshold
    lines = [
        "# Uzman görüşü: kapsam geçerlik indeksi (Davis tekniği)",
        "",
        f"Uzman sayısı: {len(report.experts)} · Madde sayısı: {len(report.items)} · "
        f"Eşik: KGİ ≥ {fmt(t)}",
        "",
        f"**Genel KGİ (madde ortalaması): {fmt(report.overall_kgi)}** · "
        f"Düzeltilecek madde: {len(report.to_revise)}",
        "",
        "## Bölümler",
        "",
        "| Bölüm | Madde | KGİ (ortalama) | Eşiğin altında |",
        "| --- | --- | --- | --- |",
    ]
    for key, name in SECTIONS.items():
        rs = [r for r in report.items if r.section == key]
        if rs:
            low = sum(1 for r in rs if r.kgi is not None and not r.kept)
            lines.append(f"| {key}. {name} | {len(rs)} | {fmt(report.section_kgi(key))} | {low} |")
    lines += ["", "## Düzeltilmesi ya da çıkarılması gereken maddeler", ""]
    if report.to_revise:
        lines += ["| Madde | Metin | 4-3 veren / puanlayan | KGİ |", "| --- | --- | --- | --- |"]
        lines += [f"| {r.id} | {r.text} | {r.agree}/{r.n} | {fmt(r.kgi)} |"
                  for r in report.to_revise]
        lines += ["", "Bu maddeler için formlardaki \"Öneri\" sütununa bakın."]
    else:
        lines.append(f"Yok: bütün puanlanan maddelerin KGİ değeri {fmt(t)} ya da üstünde.")
    unrated = [r.id for r in report.items if r.n == 0]
    if unrated:
        lines += ["", f"Hiç puanlanmamış maddeler: {', '.join(unrated)}."]
    partial = [r.id for r in report.items if 0 < r.n < len(report.experts)]
    if partial:
        lines += ["", f"Bazı uzmanların boş bıraktığı maddeler (KGİ yalnızca puanlayanlarla "
                      f"hesaplandı): {', '.join(partial)}."]
    lines += ["", "## Bütün maddeler", "",
              f"| Madde | {' | '.join(report.experts)} | KGİ | Karar |",
              f"| --- | {' | '.join('---' for _ in report.experts)} | --- | --- |"]
    for r in report.items:
        cells = " | ".join("" if x is None else str(x) for x in r.ratings)
        decision = "—" if r.kgi is None else ("korunur" if r.kept else "düzeltilir")
        lines.append(f"| {r.id} | {cells} | {fmt(r.kgi)} | {decision} |")
    lines += ["", "Kaynak: Davis, L. L. (1992). Instrument review: Getting the most from a panel "
                  "of experts. Applied Nursing Research, 5(4), 194-197. "
                  "https://doi.org/10.1016/S0897-1897(05)80008-4", ""]
    return "\n".join(lines)
