"""Static site generator for GitHub Pages.

Output (``_site/`` by default)::

    index.html        learning map + step cards (+ personal progress via JS)
    kayit.html        sign-up / profile page (data stays in localStorage)
    kaynaklar.html    official curriculum documents the map is based on
    izle-<id>.html    ad-free player page for a recommended foreign-language video
    altyazi/<id>.tr.vtt  our Turkish subtitles for those videos
    assets/style.css
    assets/app.js
    .nojekyll

Only relative links and no third-party scripts, so the site works under any
Pages sub-path and sends nothing off the device. External links (official
curriculum documents, recommended videos and readings) open the publisher's
own page in a new tab. No third-party player or widget is embedded. The only
outside request is on a player page, and only after the student presses play:
a plain ``<video>`` element loads the publisher's official file straight from
the publisher's server (``preload="none"``), with our Turkish subtitle track
from this site. So no tracker or advert ever loads. User-facing text is Turkish.
"""

from __future__ import annotations

import json
import textwrap
from html import escape
from importlib.resources import files
from pathlib import Path

from koc.curricula import Curriculum, load_curricula, resolve, validate_official
from koc.maps import LearningMap, Step, topological_order
from koc.rank.scorer import SIGNAL_LABELS, Recommendation, load_config, recommend_map
from koc.resources import (Catalog, Cue, Resource, load_catalog, load_subtitles,
                           subtitle_path, validate_resources)


Curricula = dict[str, Curriculum]
Recs = dict[int, dict[str, list[Recommendation]]]

ASSETS = ("style.css", "app.js")

# --- graph helpers ---------------------------------------------------------


def depths(lmap: LearningMap) -> dict[int, int]:
    """Longest-path depth of each step (0 for steps without prereqs)."""
    depth: dict[int, int] = {}
    for sid in topological_order(lmap):
        prereq = lmap.step(sid).prereq
        depth[sid] = 1 + max((depth[p] for p in prereq), default=-1)
    return depth


def _ancestors(lmap: LearningMap) -> dict[int, set[int]]:
    anc: dict[int, set[int]] = {}
    for sid in topological_order(lmap):
        acc: set[int] = set()
        for p in lmap.step(sid).prereq:
            acc |= {p} | anc[p]
        anc[sid] = acc
    return anc


def reduced_edges(lmap: LearningMap) -> list[tuple[int, int]]:
    """Transitive reduction of the prereq graph as (prereq, step) pairs.

    An edge p -> s is dropped when p is already an ancestor of another prereq
    of s; the diagram stays readable and the full list is shown on each card.
    """
    anc = _ancestors(lmap)
    edges = []
    for s in lmap.steps:
        for p in s.prereq:
            if not any(p in anc[q] for q in s.prereq if q != p):
                edges.append((p, s.id))
    return sorted(edges)


# --- SVG -------------------------------------------------------------------

NODE_W, NODE_H = 236, 58
GAP_X, GAP_Y = 28, 42
PAD = 16
WRAP = 27  # characters per title line inside a node


def _node_label(step: Step) -> list[str]:
    lines = textwrap.wrap(step.title, WRAP) or [""]
    if len(lines) > 2:
        lines = [lines[0], textwrap.shorten(" ".join(lines[1:]), WRAP, placeholder="…")]
    return lines


def render_svg(lmap: LearningMap) -> str:
    depth = depths(lmap)
    layers: dict[int, list[int]] = {}
    for sid in topological_order(lmap):
        layers.setdefault(depth[sid], []).append(sid)
    widest = max(len(v) for v in layers.values())
    width = PAD * 2 + widest * NODE_W + (widest - 1) * GAP_X
    height = PAD * 2 + len(layers) * NODE_H + (len(layers) - 1) * GAP_Y

    pos: dict[int, tuple[float, float]] = {}
    for d, ids in layers.items():
        row_w = len(ids) * NODE_W + (len(ids) - 1) * GAP_X
        x0 = (width - row_w) / 2
        for i, sid in enumerate(ids):
            pos[sid] = (x0 + i * (NODE_W + GAP_X), PAD + d * (NODE_H + GAP_Y))

    out = [
        f'<svg class="graph" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'role="img" aria-labelledby="graph-title">',
        f'<title id="graph-title">{escape(lmap.title)} önkoşul grafı</title>',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" class="arrowhead"/></marker></defs>',
    ]

    def edge(p: int, s: int, cls: str) -> str:
        px, py = pos[p]
        sx, sy = pos[s]
        if depth[p] == depth[s]:  # same row (soft edge): side to side
            left_to_right = px < sx
            x1 = px + (NODE_W if left_to_right else 0)
            x2 = sx + (0 if left_to_right else NODE_W)
            y = py + NODE_H / 2
            return f'<path class="{cls}" d="M{x1:.1f},{y:.1f} L{x2:.1f},{y:.1f}"/>'
        x1, y1 = px + NODE_W / 2, py + NODE_H
        x2, y2 = sx + NODE_W / 2, sy
        my = (y1 + y2) / 2
        return (f'<path class="{cls}" d="M{x1:.1f},{y1:.1f} C{x1:.1f},{my:.1f} '
                f'{x2:.1f},{my:.1f} {x2:.1f},{y2:.1f}"/>')

    for p, s in reduced_edges(lmap):
        out.append(edge(p, s, "edge"))
    for s in lmap.steps:
        for r in s.recommended:
            out.append(edge(r, s.id, "edge soft"))

    for sid, (x, y) in pos.items():
        step = lmap.step(sid)
        cls = "node adv" if step.level else "node"
        lines = _node_label(step)
        first_y = y + NODE_H / 2 - (len(lines) - 1) * 9 + 5
        tspans = "".join(
            f'<tspan x="{x + 44:.1f}" y="{first_y + i * 18:.1f}">{escape(t)}</tspan>'
            for i, t in enumerate(lines)
        )
        out.append(
            f'<a href="#adim-{sid}" class="{cls}" data-step="{sid}">'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{NODE_W}" height="{NODE_H}" rx="10"/>'
            f'<circle cx="{x + 22:.1f}" cy="{y + NODE_H / 2:.1f}" r="13"/>'
            f'<text class="num" x="{x + 22:.1f}" y="{y + NODE_H / 2 + 5:.1f}">{sid}</text>'
            f'<text class="label">{tspans}</text></a>'
        )
    out.append("</svg>")
    return "\n".join(out)


def _black_hole_svg(*, size_class: str = "", hero: bool = False) -> str:
    """Stylised black hole: dark core, photon ring, tilted accretion disk.

    Gradient ids differ per use so the logo and hero can share a page.
    """
    p = "h" if hero else "l"
    glow = (f'<circle cx="100" cy="100" r="92" fill="url(#{p}glow)"/>' if hero else "")
    return (
        f'<svg viewBox="0 0 200 200" aria-hidden="true" class="{size_class}">'
        "<defs>"
        f'<radialGradient id="{p}glow"><stop offset="35%" stop-color="#ff9a3c" stop-opacity=".35"/>'
        '<stop offset="100%" stop-color="#ff9a3c" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="{p}disk" x1="0" x2="1">'
        '<stop offset="0" stop-color="#b79dff"/><stop offset=".45" stop-color="#ff9a3c"/>'
        '<stop offset=".7" stop-color="#ffd59a"/><stop offset="1" stop-color="#ff7a2f"/>'
        "</linearGradient></defs>"
        f"{glow}"
        '<g transform="rotate(-14 100 100)">'
        f'<ellipse cx="100" cy="100" rx="88" ry="22" fill="none" stroke="url(#{p}disk)" '
        'stroke-width="9" opacity=".55"/>'
        '<circle cx="100" cy="100" r="44" fill="#000"/>'
        '<circle cx="100" cy="100" r="47" fill="none" stroke="#ffd59a" stroke-width="3" opacity=".9"/>'
        f'<path d="M12,100 A88,22 0 0 0 188,100" fill="none" stroke="url(#{p}disk)" '
        'stroke-width="11" stroke-linecap="round"/>'
        "</g></svg>"
    )


LOCK_ICON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>'
)
ALERT_ICON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.01"/></svg>'
)


# --- shared layout ---------------------------------------------------------


def map_json(lmap: LearningMap) -> str:
    """Map data for app.js, safe to embed inside a <script> element."""
    data = {
        "id": lmap.id,
        "order": topological_order(lmap),
        "steps": [
            {
                "id": s.id,
                "title": s.title,
                "level": s.level,
                "placement": (
                    {"answer": s.placement.answer} if s.placement else None
                ),
            }
            for s in lmap.steps
        ],
    }
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _layout(lmap: LearningMap, *, page: str, title: str, description: str, body: str) -> str:
    nav = {"home": ("index.html", "Harita"), "sources": ("kaynaklar.html", "Kaynaklar"),
           "register": ("kayit.html", "Kaydol")}
    links = []
    for key, (href, label) in nav.items():
        cur = ' aria-current="page"' if key == page else ""
        extra = " data-nav-profile" if key == "register" else ""
        links.append(f'<a href="{href}"{cur}{extra}>{label}</a>')
    source = escape(lmap.source.name) if lmap.source else f"{escape(lmap.id)}.yaml"
    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<meta name="theme-color" content="#0b0d1a">
<link rel="stylesheet" href="assets/style.css">
</head>
<body data-page="{page}">
<header class="top"><div class="wrap">
<a class="brand" href="index.html">{_black_hole_svg()}<span>Eğitim Koçu</span></a>
<nav aria-label="Ana menü">{"".join(links)}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="site"><div class="wrap">
<p>Pilot sürüm · Profilin ve ilerlemen yalnızca bu cihazdaki tarayıcında saklanır.</p>
<p>Öğrenme iskelesi resmî öğretim programlarına dayanır: <a href="kaynaklar.html">kaynaklar</a>.
Harita <code>{source}</code> dosyasından üretilmiştir.</p>
<p>Okumalar yayıncılarının kendi sayfalarında açılır. Yabancı dildeki videoları Türkçe altyazıyla
kendi reklamsız oynatıcımızda izleyebilirsin; video dosyası yayıncının sunucusundan gelir.
<a href="kaynaklar.html#oneriler">Öneriler nasıl seçiliyor?</a></p>
</div></footer>
<script type="application/json" id="map-data">{map_json(lmap)}</script>
<script src="assets/app.js" defer></script>
</body>
</html>
"""


# --- home page ---------------------------------------------------------------


def _refs(ids: tuple[int, ...]) -> str:
    return ", ".join(f'<a href="#adim-{i}">{i}</a>' for i in ids)


EXT = 'target="_blank" rel="noopener noreferrer"'


def _official_block(step: Step, curricula: Curricula) -> str:
    refs = [resolve(r, curricula) for r in step.official]
    beyond = (f'<p class="beyond"><strong>Programların ötesinde:</strong> '
              f'{escape(step.beyond_official)}</p>' if step.beyond_official else "")
    if not refs:
        return (f'<div class="official none"><p class="official-sum">'
                f'Resmî öğretim programlarında karşılığı yok</p>{beyond}</div>')
    countries = []
    for cur, _ in refs:
        if cur.country_name not in countries:
            countries.append(cur.country_name)
    items = []
    for cur, it in refs:
        old = ' <span class="chip old">önceki program</span>' if cur.status == "superseded" else ""
        excerpt = f'<p class="excerpt">… {escape(it.excerpt)}</p>' if it.excerpt else ""
        tr = (f'<p class="tr"><span>Çeviri (resmî değil):</span> {escape(it.tr)}</p>'
              if it.tr else "")
        page = f", s. {it.page}" if it.page else ""
        items.append(
            f'<li><span class="cc">{escape(cur.country)}</span><div>'
            f'<a href="{escape(cur.item_url(it))}" {EXT}>{escape(cur.short)} · '
            f'<strong>{escape(it.code)}</strong>{page}</a>{old}'
            f'<q lang="{escape(cur.language)}">{escape(it.text)}</q>{excerpt}{tr}</div></li>'
        )
    return (
        f'<details class="official"><summary class="official-sum">Resmî program karşılığı: '
        f'{escape(", ".join(countries))} · {len(refs)} madde</summary>'
        f'<ul>{"".join(items)}</ul></details>{beyond}'
    )


# --- recommendations -----------------------------------------------------------

FORMAT_LABELS = {"video": "Video", "article": "Makale", "guide": "Rehber / çalışma kâğıdı",
                 "paper": "Hakemli makale", "review": "Derleme", "book": "Kitap",
                 "proceedings": "Konferans bildirisi"}
LEVEL_LABELS = {"sezgisel": "formülsüz", "formüllü": "formüllü", "ileri": "ileri düzey"}
LANG_LABELS = {"tr": "Türkçe", "en": "İngilizce"}
KIND_HEADINGS = {"video": "Videolar", "text": "Okumalar"}


def _pct(x: float) -> str:
    return f"%{round(x * 100)}"


def _why(rec: Recommendation, catalog: Catalog) -> str:
    r = rec.resource
    plat = catalog.platform(r)
    rows = []
    for key, part in rec.contributions.items():
        value = getattr(rec.features, key)
        rows.append(
            f'<li><span>{SIGNAL_LABELS[key]}</span>'
            f'<span class="bar" aria-hidden="true"><i style="width:{round(value * 100)}%"></i></span>'
            f'<span class="val">{_pct(value)}</span></li>')
    notes = [f"<strong>{escape(plat.name)}:</strong> {escape(plat.owner)}. {escape(plat.why)}"]
    pop = r.popularity
    if pop is not None:
        pct = (f", yayın yılındaki yayınların %{pop.percentile}'inden fazla atıf"
               if pop.percentile is not None else "")
        notes.append(f"Atıf sayısı: {pop.cited_by:,}".replace(",", ".")
                     + f"{pct} (OpenAlex, {escape(pop.fetched_at)}).")
    else:
        notes.append("Popülerlik verisi yok (web sayfaları ve videolar için atıf ölçülmüyor); "
                     "bu sinyal nötr sayıldı.")
    if rec.repeats:
        notes.append("Aynı yayıncıdan önceki öneriler olduğu için çeşitlilik indirimi uygulandı.")
    notes.append(f"Lisans / kullanım: {escape(r.license)}.")
    return (f'<details class="why"><summary>Neden bu kaynak? · puan {rec.score:.2f}</summary>'
            f'<ul class="signals">{"".join(rows)}</ul>'
            f'{"".join(f"<p>{n}</p>" for n in notes)}</details>')


def _rec_item(rec: Recommendation, catalog: Catalog) -> str:
    r = rec.resource
    plat = catalog.platform(r)
    title = (f'<a href="{escape(r.url)}" {EXT}>{escape(r.title)}</a>' if r.url
             else f'<cite>{escape(r.title)}</cite>')
    meta = [plat.name, LANG_LABELS.get(r.language, r.language), LEVEL_LABELS[r.level],
            FORMAT_LABELS[r.format]]
    if r.year:
        meta.append(str(r.year))
    authors = f'<p class="rec-authors">{escape(r.authors)}</p>' if r.authors else ""
    where = ('<p class="rec-authors">Basılı kitap: okul ya da halk kütüphanesinde arayabilirsin.</p>'
             if not r.url else "")
    return (f'<li class="rec">{title}{authors}'
            f'<p class="rec-meta">{escape(" · ".join(meta))}</p>'
            f'<p class="rec-note">{escape(r.note)}</p>{where}{_turkish_line(r, plat.name)}'
            f'{_why(rec, catalog)}</li>')


def player_page(r: Resource) -> str:
    return f"izle-{r.id}.html"


def _turkish_line(r: Resource, publisher: str) -> str:
    """How a student can watch this video in Turkish (empty for Turkish videos/readings)."""
    if r.kind != "video" or r.language == "tr" or r.turkish is None:
        return ""
    if r.turkish == "subtitles":
        inner = (f'<a href="{player_page(r)}">{CC_ICON}Türkçe altyazılı izle</a>'
                 '<span>reklamsız oynatıcı · çeviri bizim</span>')
    elif r.turkish == "no_speech":
        inner = (f'<a href="{player_page(r)}">{PLAY_ICON}Reklamsız izle</a>'
                 '<span>konuşmasız · Türkçe açıklamalı</span>')
    elif r.turkish == "publisher":
        inner = (f'<a href="{escape(r.turkish_url or "")}" {EXT}>{CC_ICON}'
                 f'{escape(publisher)} Türkçe\'de izle</a><span>yayıncının Türkçe sürümü</span>')
    else:
        return '<p class="tr-watch none">Türkçe altyazı henüz yok</p>'
    return f'<p class="tr-watch">{inner}</p>'


PLAY_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true" class="cc-icon"><rect x="2.5" y="5" '
             'width="19" height="14" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/>'
             '<path d="M10 9.2v5.6l4.8-2.8z" fill="currentColor"/></svg>')
CC_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true" class="cc-icon"><rect x="2.5" y="5" width="19" '
           'height="14" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/>'
           '<path d="M10.5 10.2a2.4 2.4 0 1 0 0 3.6M17 10.2a2.4 2.4 0 1 0 0 3.6" fill="none" '
           'stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>')


def _recs_block(step: Step, recs: Recs | None, catalog: Catalog | None, per_kind: int = 3) -> str:
    if not recs or catalog is None:
        return ""
    by_kind = recs.get(step.id, {})
    cols = []
    for kind in ("video", "text"):
        items = by_kind.get(kind, [])
        few = ("" if len(items) >= per_kind else
               f'<p class="few">Ölçütlerimize uyan yalnızca {len(items)} '
               f'{"video" if kind == "video" else "yazılı kaynak"} bulundu.</p>')
        cols.append(f'<div class="rec-col"><h4>{KIND_HEADINGS[kind]}</h4>'
                    f'<ol class="rec-list">{"".join(_rec_item(r, catalog) for r in items)}</ol>'
                    f'{few}</div>')
    n_vid = len(by_kind.get("video", []))
    n_txt = len(by_kind.get("text", []))
    return (f'<details class="recs"><summary>Öneriler: {n_vid} video · {n_txt} okuma</summary>'
            f'<p class="rec-hint">Bağlantılar yayıncının kendi sayfasında, yeni sekmede açılır. '
            f'Hepsi reklamsız, kâr amacı gütmeyen ya da kamu kaynaklarıdır.</p>'
            f'<div class="rec-cols">{"".join(cols)}</div></details>')


def _step_card(step: Step, curricula: Curricula, recs: Recs | None = None,
               catalog: Catalog | None = None) -> str:
    adv = " adv" if step.level else ""
    level = step.level or "14-18"
    goal = (f'<p class="goal">{escape(step.goal)}</p>' if step.goal
            else '<p class="goal none">Hedef henüz yazılmadı.</p>')
    meta = [f"Önkoşul: {_refs(step.prereq)}" if step.prereq else "Önkoşul yok"]
    if step.recommended:
        meta.append(f"Önce şunu çalışman önerilir: {_refs(step.recommended)}")
    return (
        f'<li class="step{adv}" id="adim-{step.id}" data-step="{step.id}">'
        f'<div class="step-num" aria-hidden="true">{step.id}</div>'
        f"<div>"
        f'<h3><span class="visually-hidden">Adım {step.id}: </span>{escape(step.title)} '
        f'<span class="chip{adv}">{escape(level)} yaş</span>'
        f'<span class="chip next" data-next-chip="{step.id}" hidden>Sıradaki adımın</span></h3>'
        f"{goal}<p class=\"meta\">{' · '.join(meta)}</p>"
        f"{_official_block(step, curricula)}"
        f"{_recs_block(step, recs, catalog)}"
        f"</div>"
        f'<button type="button" class="done-toggle" data-toggle="{step.id}" '
        f'aria-pressed="false" hidden>Tamamladım</button>'
        f"</li>"
    )


def render_home(lmap: LearningMap, curricula: Curricula, catalog: Catalog | None = None,
                config: dict | None = None) -> str:
    validate_official(lmap, curricula)
    recs = None
    if catalog is not None:
        validate_resources(lmap, catalog)
        recs = recommend_map(lmap, catalog, config or load_config())
    order = topological_order(lmap)
    cards = "\n".join(_step_card(lmap.step(sid), curricula, recs, catalog) for sid in order)
    audience = f"{escape(lmap.audience)} yaş" if lmap.audience else ""
    body = f"""
<section class="hero">
<div>
<p class="eyebrow">Fizik{" · " + audience if audience else ""}</p>
<h1>{escape(lmap.title)}</h1>
<p class="lead">Işığın bile kaçamadığı cisimleri {len(order)} adımda, basitten karmaşığa öğren.
Her adım bir öncekinin üzerine kurulur.</p>
<div data-guest>
<div class="actions">
<a class="btn primary" href="kayit.html">Profilini oluştur</a>
<a class="btn ghost" href="#harita">Haritaya göz at</a>
</div>
</div>
<div class="member-box" data-member hidden>
<p class="greet">Merhaba, <strong data-nickname></strong>!</p>
<div class="progress" data-progress role="progressbar" aria-label="İlerleme"
 aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span data-progress-bar></span></div>
<p class="progress-label" data-progress-label></p>
<a class="btn primary" data-next-link href="#adimlar">Sıradaki adım</a>
</div>
</div>
<div class="hero-art">{_black_hole_svg(size_class="disk-art", hero=True)}</div>
</section>

<section class="block" id="harita" aria-labelledby="harita-h">
<h2 id="harita-h">Öğrenme haritası</h2>
<p class="sub">Oklar hangi adımın hangisine dayandığını gösterir. Bir kutuya dokunarak o adıma git.</p>
<div class="panel">
<div class="legend" aria-hidden="true">
<span><i class="sw core"></i>Çekirdek yol</span>
<span><i class="sw adv"></i>Derinleşme (16-18 yaş)</span>
<span><i class="sw done"></i>Tamamlandı</span>
<span><i class="ln"></i>Önkoşul</span>
<span><i class="ln soft"></i>Önerilen sıra</span>
</div>
<div class="graph-wrap">
{render_svg(lmap)}
</div>
</div>
</section>

<section class="block" id="adimlar" aria-labelledby="adimlar-h">
<h2 id="adimlar-h">Adımlar</h2>
<p class="sub">Önerilen çalışma sırası. Şemada yalnızca doğrudan önkoşullar var; tümü kartlarda yazar.
Her adımın hangi resmî öğretim programı maddesine dayandığını kartında görebilirsin.</p>
<ol class="steps">
{cards}
</ol>
</section>
"""
    return _layout(
        lmap, page="home",
        title=f"{lmap.title} — öğrenme haritası",
        description=f"{lmap.title} konusu için adım adım öğrenme haritası ({audience}).",
        body=body,
    )


# --- sign-up page --------------------------------------------------------------

AGES = (14, 15, 16, 17, 18)
GRADES = (("9", "9"), ("10", "10"), ("11", "11"), ("12", "12"), ("diger", "Diğer"))


def _chips(name: str, items: list[tuple[str, str]]) -> str:
    return "".join(
        f'<label><input type="radio" name="{name}" value="{escape(v)}" required>'
        f"<span>{escape(t)}</span></label>"
        for v, t in items
    )


def _question(step: Step, index: int) -> str:
    assert step.placement is not None
    name = f"q-{step.id}"
    opts = "".join(
        f'<label><input type="radio" name="{name}" value="{i}">'
        f"<span>{escape(o)}</span></label>"
        for i, o in enumerate(step.placement.options)
    )
    opts += (f'<label class="unsure"><input type="radio" name="{name}" value="-1">'
             f"<span>Emin değilim</span></label>")
    return (f'<fieldset class="question"><legend>{index}. {escape(step.placement.question)}</legend>'
            f'<div class="choices">{opts}</div></fieldset>')


def render_register(lmap: LearningMap) -> str:
    placed = [lmap.step(sid) for sid in topological_order(lmap) if lmap.step(sid).placement]
    questions = "\n".join(_question(s, i) for i, s in enumerate(placed, 1))
    body = f"""
<div class="narrow">
<div class="page-head">
<p class="eyebrow">Kayıt</p>
<h1>Profilini oluştur</h1>
<p class="lead">Birkaç kısa soruyla sana uygun başlangıç adımını bulalım. Yaklaşık 2 dakika sürer.</p>
</div>

<p class="notice">{LOCK_ICON}<span>Bilgilerin yalnızca bu cihazdaki tarayıcında saklanır, hiçbir sunucuya
gönderilmez. Gerçek adını, e-postanı ya da okulunu sormuyoruz. Profilini istediğin an silebilirsin.</span></p>

<noscript><p class="notice warn">{ALERT_ICON}<span>Kayıt için tarayıcında JavaScript açık olmalı.
Haritaya kayıt olmadan da <a href="index.html">göz atabilirsin</a>.</span></p></noscript>

<p class="notice warn" data-storage-error hidden>{ALERT_ICON}<span>Tarayıcın bu sitenin veri
saklamasına izin vermiyor (gizli sekme olabilir), bu yüzden profil kaydedilemiyor.
Haritaya kayıt olmadan da <a href="index.html">göz atabilirsin</a>.</span></p>

<section class="card" data-profile-view hidden aria-labelledby="profil-h">
<h2 id="profil-h">Profilin</h2>
<dl class="profile">
<dt>Takma ad</dt><dd data-p-nickname></dd>
<dt>Yaş</dt><dd data-p-age></dd>
<dt>Sınıf</dt><dd data-p-grade></dd>
<dt>İlerleme</dt><dd data-p-progress></dd>
</dl>
<div class="actions">
<a class="btn primary" href="index.html#adimlar">Haritaya dön</a>
<button type="button" class="btn" data-retake>Yoklamayı yeniden yap</button>
<button type="button" class="btn danger" data-delete>Profilimi sil</button>
</div>
</section>

<form id="register" class="card" novalidate hidden>
<ol class="stepper" aria-label="Kayıt adımları">
<li aria-current="step">Seni tanıyalım</li><li>Bilgi yoklaması</li><li>Başlangıç adımın</li>
</ol>

<fieldset data-form-page="1">
<legend>Seni tanıyalım</legend>
<div class="field">
<label for="nickname">Takma ad <span class="opt">(isteğe bağlı)</span></label>
<input type="text" id="nickname" name="nickname" maxlength="20" autocomplete="off"
 spellcheck="false" aria-describedby="nickname-hint">
<p class="hint" id="nickname-hint">Gerçek adını yazmana gerek yok. Sana nasıl seslenelim?</p>
</div>
<div class="field"><fieldset><legend>Yaşın</legend>
<div class="chips">{_chips("age", [(str(a), str(a)) for a in AGES])}</div>
<p class="hint">Bu pilot 14-18 yaş için hazırlandı.</p>
</fieldset></div>
<div class="field"><fieldset><legend>Sınıfın</legend>
<div class="chips">{_chips("grade", list(GRADES))}</div>
</fieldset></div>
<p class="error" data-error role="alert"></p>
<div class="form-nav"><button type="button" class="btn primary" data-next>Devam</button></div>
</fieldset>

<fieldset data-form-page="2" hidden>
<legend>Kısa bilgi yoklaması</legend>
<p class="hint">Bu bir sınav değil, not almıyoruz. Sadece nereden başlaman gerektiğini buluyoruz.
Bilmiyorsan “Emin değilim”i seç.</p>
{questions}
<p class="error" data-error role="alert"></p>
<div class="form-nav">
<button type="button" class="btn ghost" data-back>Geri</button>
<button type="submit" class="btn primary">Sonucu gör</button>
</div>
</fieldset>

<section data-form-page="3" hidden aria-labelledby="sonuc-h">
<h2 id="sonuc-h">Hazırsın, <span data-nickname></span>!</h2>
<p class="hint">Senin için önerdiğimiz başlangıç adımı:</p>
<div class="result-step" data-result-step hidden>
<div class="step-num" data-r-num></div>
<div><strong data-r-title></strong><small data-r-note></small></div>
</div>
<p data-known></p>
<div class="actions"><a class="btn primary" data-go href="index.html">Haritaya git</a></div>
</section>
</form>
</div>
"""
    return _layout(
        lmap, page="register",
        title="Profilini oluştur — Eğitim Koçu",
        description="Kısa sorularla sana uygun başlangıç adımını bul. Bilgilerin cihazında kalır.",
        body=body,
    )


# --- player pages ----------------------------------------------------------------


def subtitle_text(resource_id: str) -> str:
    return subtitle_path(resource_id).read_text(encoding="utf-8")


def _cue_time(ts: str) -> str:
    h, m, sec = ts.split(":")
    total = int(h) * 60 + int(m)
    return f"{total}:{sec[:2]}"


def render_player(lmap: LearningMap, r: Resource, catalog: Catalog,
                  cues: list[Cue] | None = None) -> str:
    """Ad-free page that plays the publisher's official file with our Turkish track."""
    if not r.video_file:
        raise ValueError(f"{r.id}: oynatıcı sayfası için video_file gerekli")
    plat = catalog.platform(r)
    step_id = max(r.steps, key=lambda i: (r.steps[i], -i))
    step = lmap.step(step_id)
    track = (f'\n<track kind="subtitles" srclang="tr" label="Türkçe" '
             f'src="altyazi/{escape(r.id)}.tr.vtt" default>' if r.turkish == "subtitles" else "")
    if r.turkish == "subtitles" and cues:
        lines = "".join(
            f'<li><time>{_cue_time(c.start)}</time><span>'
            f'{"<br>".join(escape(x) for x in c.text.split(chr(10)))}</span></li>'
            for c in cues)
        text_block = (f'<details class="transcript"><summary>Türkçe metnin tamamı</summary>'
                      f'<ol>{lines}</ol></details>')
        about = ("Altyazılar, yayıncının resmî İngilizce altyazısından bizim yaptığımız "
                 "<strong>resmî olmayan</strong> Türkçe çeviridir. Altyazı görünmüyorsa "
                 "oynatıcının altyazı (CC) düğmesinden <em>Türkçe</em>'yi seç.")
        source_caps = (f' · <a href="{escape(r.captions_en or "")}" {EXT}>İngilizce özgün '
                       f'altyazı</a>')
    else:
        text_block = f'<p class="tr-note">{escape(r.turkish_note or "")}</p>'
        about = "Bu videoda konuşma yok; ne gördüğünü aşağıdaki Türkçe açıklama anlatıyor."
        source_caps = ""
    update = (f'<div class="notice update"><strong>Güncelleme:</strong> {escape(r.update_note)}</div>'
              if r.update_note else "")
    body = f"""
<div class="page-head">
<p class="eyebrow"><a href="index.html#adim-{step.id}">Adım {step.id}: {escape(step.title)}</a></p>
<h1>{escape(r.title)}</h1>
<p class="lead">{escape(r.note)}</p>
</div>
<figure class="player">
<video controls preload="none" playsinline src="{escape(r.video_file)}">{track}
Tarayıcın bu videoyu oynatamıyor. <a href="{escape(r.url or "")}" {EXT}>Yayıncının sayfasında izle</a>.
</video>
<figcaption>{about}</figcaption>
</figure>
{update}
<section class="card doc">
<h2>{"Türkçe altyazı" if r.turkish == "subtitles" else "Türkçe açıklama"}</h2>
{text_block}
</section>
<section class="card doc credits">
<h2>Kaynak ve gizlilik</h2>
<ul class="beyond-list">
<li>Video: <strong>{escape(plat.name)}</strong> ({escape(plat.owner)}) ·
<a href="{escape(r.url or "")}" {EXT}>özgün sayfa</a>{source_caps}.</li>
<li>Lisans / kullanım: {escape(r.license)}. Video dosyasını kopyalamıyoruz; yayıncının kendi
sunucusundan oynatılır.</li>
<li>Oynat'a basana kadar hiçbir şey yüklenmez. Bastığında video dosyası doğrudan yayıncının
sunucusundan gelir; reklam, öneri listesi ya da izleyici (tracker) yoktur.</li>
<li>Boyut uyarısı: video mobil veride yüksek veri harcayabilir; mümkünse Wi-Fi kullan.</li>
</ul>
<p><a class="btn" href="index.html#adim-{step.id}">← Haritaya dön · Adım {step.id}</a></p>
</section>
"""
    return _layout(lmap, page="player", title=f"{r.title} — Türkçe izle",
                   description=f"{r.title}: reklamsız oynatıcı ve Türkçe destek.", body=body)


# --- sources page --------------------------------------------------------------


def _method_section(catalog: Catalog, config: dict) -> str:
    used = {r.publisher for r in catalog.resources}
    rows = []
    for key in sorted(used, key=lambda k: (-catalog.platforms[k].trust, catalog.platforms[k].name)):
        p = catalog.platforms[key]
        kinds = sorted({FORMAT_LABELS[r.format] for r in catalog.resources if r.publisher == key})
        rows.append(
            f"<tr><th scope=\"row\">{escape(p.name)}</th><td>{escape(p.owner)}</td>"
            f"<td>{'Hayır' if not p.ads else 'Evet'}</td><td>{escape(', '.join(kinds))}</td>"
            f"<td>{_pct(p.trust)}</td></tr>")
    weights = "".join(f"<li>{SIGNAL_LABELS[k]}: <strong>{_pct(w)}</strong></li>"
                      for k, w in config["weights"].items())
    n_vid = sum(r.kind == "video" for r in catalog.resources)
    n_txt = len(catalog.resources) - n_vid
    n_sub, n_ns, n_pub = (sum(r.turkish == m for r in catalog.resources)
                          for m in ("subtitles", "no_speech", "publisher"))
    return f"""
<section class="card doc" id="oneriler">
<p class="eyebrow">Video ve okuma önerileri</p>
<h2>Öneriler nasıl seçiliyor?</h2>
<p class="sub">Her adım için {n_vid} video ve {n_txt} yazılı kaynaktan oluşan elle derlenmiş bir
aday havuzundan en uygun 3 video ve 3 okuma seçilir. Bağlantılar en son {escape(catalog.checked)}
tarihinde tek tek kontrol edildi.</p>
<ul class="beyond-list">
<li><strong>Videolar yalnızca reklamsız, kâr amacı gütmeyen ya da kamu kurumlarından gelir</strong>
(ör. Khan Academy, NASA, ESO, LIGO). Başka bir sitenin oynatıcısını gömmüyoruz, bu yüzden sitemizde
hiçbir izleyici (tracker) ya da reklam yüklenmez.</li>
<li><strong>Yabancı dildeki videolara Türkçe destek:</strong> {n_sub} videoyu, yayıncının resmî
İngilizce altyazısından çevirdiğimiz Türkçe altyazıyla kendi reklamsız oynatıcımızda izleyebilirsin
(çeviriler resmî değildir). Konuşmasız {n_ns} animasyona Türkçe açıklama yazdık. {n_pub} Khan Academy
videosu yayıncının Türkçe sitesinde açılır. Video dosyası her zaman yayıncının kendi sunucusundan,
yalnızca oynat'a basınca yüklenir.</li>
<li><strong>Yazılı kaynaklar</strong>: popüler bilim makaleleri, hakemli makaleler, derlemeler ve
kitaplar. 14-15 yaş adımlarında ileri düzey araştırma makaleleri önerilmez.</li>
<li><strong>Popülerlik</strong>, yazılı kaynaklarda OpenAlex'ten alınan atıf sayısının yayın yılına
göre yüzdeliğidir. Popülerlik eğitimsel kaliteyi tek başına göstermediği için düşük ağırlıklıdır.
Videolar ve web sayfaları için atıf verisi olmadığından bu sinyal nötr sayılır.</li>
<li>Aynı yayıncıdan gelen öneriler indirimli puanlanır; böylece üç öneri aynı anlatımı tekrarlamaz.</li>
<li>Türkçe kaynaklar önceliklidir.</li>
</ul>
<h3>Puanın bileşenleri (geçici ağırlıklar)</h3>
<ul class="beyond-list">{weights}</ul>
<p class="sub">Ağırlıklar şimdilik elle verildi; uzmanların puanladığı altın küme hazır olunca
veriyle öğrenilecek.</p>
<h3>Yayıncılar</h3>
<div class="table-wrap"><table class="pubs">
<thead><tr><th scope="col">Yayıncı</th><th scope="col">Kim?</th><th scope="col">Reklam</th>
<th scope="col">Önerilen türler</th><th scope="col">Güven</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
</section>
"""


def render_sources(lmap: LearningMap, curricula: Curricula, catalog: Catalog | None = None,
                   config: dict | None = None) -> str:
    validate_official(lmap, curricula)
    used: dict[str, list[int]] = {}
    for sid in topological_order(lmap):
        for ref in lmap.step(sid).official:
            used.setdefault(ref, []).append(sid)

    docs = []
    for cur in sorted(curricula.values(), key=lambda c: (c.country != "TR", c.country, -c.year)):
        rows = []
        for it in cur.items:
            steps = used.get(f"{cur.id}:{it.code}", [])
            step_links = ", ".join(f'<a href="index.html#adim-{i}">{i}</a>' for i in steps) or "—"
            tr = (f'<p class="tr"><span>Çeviri (resmî değil):</span> {escape(it.tr)}</p>'
                  if it.tr else "")
            page = f"s. {it.page}" if it.page else "bağlantı"
            rows.append(
                f'<li><div><a href="{escape(cur.item_url(it))}" {EXT}><strong>{escape(it.code)}</strong>'
                f' · {page}</a><q lang="{escape(cur.language)}">{escape(it.text)}</q>{tr}</div>'
                f'<span class="used">Adım: {step_links}</span></li>'
            )
        status = ('<span class="chip">yürürlükte</span>' if cur.status == "current"
                  else '<span class="chip old">önceki program</span>')
        docs.append(
            f'<article class="card doc"><p class="eyebrow">{escape(cur.country_name)} · {cur.year}</p>'
            f'<h2>{escape(cur.title)} {status}</h2>'
            f'<dl class="doc-meta"><dt>Yayımlayan</dt><dd>{escape(cur.issuer)}</dd>'
            f'<dt>Belge</dt><dd><a href="{escape(cur.url)}" {EXT}>{escape(cur.url)}</a></dd>'
            f'<dt>Erişim</dt><dd>{escape(cur.retrieved)}</dd>'
            f'<dt>Lisans</dt><dd>{escape(cur.license)}</dd></dl>'
            f'<ul class="items">{"".join(rows)}</ul></article>'
        )

    beyond = "".join(
        f'<li><a href="index.html#adim-{s.id}">Adım {s.id}: {escape(s.title)}</a> — '
        f'{escape(s.beyond_official)}</li>'
        for s in (lmap.step(i) for i in topological_order(lmap)) if s.beyond_official
    )
    countries = sorted({c.country_name for c in curricula.values()})
    body = f"""
<div class="page-head">
<p class="eyebrow">Kaynaklar</p>
<h1>Resmî öğretim programları</h1>
<p class="lead">Öğrenme iskelesindeki adımlar, aşağıdaki resmî öğretim programlarındaki
kazanımlara dayanır ({escape(", ".join(countries))}).</p>
</div>
<div class="notice">{LOCK_ICON}<span>Maddeler belgelerden <strong>birebir</strong> alınmıştır ve sayfa
numarasıyla belgeye bağlanır. İngilizce maddelerin Türkçeleri bizim çevirimizdir, <strong>resmî
değildir</strong>. Belgeler yalnızca alıntılanır ve bağlantıyla gösterilir, kopyalanmaz.</span></div>
{"".join(docs)}
<section class="card doc">
<h2>Resmî programların ötesindeki kısımlar</h2>
<p class="sub">Aşağıdaki konular incelenen programlarda geçmiyor; zenginleştirme olarak sunulur.</p>
<ul class="beyond-list">{beyond}</ul>
</section>
{_method_section(catalog, config or load_config()) if catalog is not None else ""}
"""
    return _layout(
        lmap, page="sources",
        title="Kaynaklar — resmî öğretim programları",
        description="Öğrenme haritasının dayandığı resmî öğretim programları ve kazanımlar.",
        body=body,
    )


# --- build -------------------------------------------------------------------


def build_site(lmap: LearningMap, out_dir: Path, curricula: Curricula | None = None,
               catalog: Catalog | None = None) -> Path:
    """Write the site into ``out_dir``; returns the path of ``index.html``.

    ``catalog`` defaults to ``data/resources/<map id>.yaml`` when that file exists.
    """
    curricula = load_curricula() if curricula is None else curricula
    if catalog is None:
        try:
            catalog = load_catalog(lmap.id)
        except FileNotFoundError:
            catalog = None
    validate_official(lmap, curricula)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "assets").mkdir(exist_ok=True)
    web = files("koc") / "web"
    for name in ASSETS:
        (out_dir / "assets" / name).write_text(
            (web / name).read_text(encoding="utf-8"), encoding="utf-8")
    index = out_dir / "index.html"
    index.write_text(render_home(lmap, curricula, catalog), encoding="utf-8")
    (out_dir / "kaynaklar.html").write_text(render_sources(lmap, curricula, catalog),
                                            encoding="utf-8")
    (out_dir / "kayit.html").write_text(render_register(lmap), encoding="utf-8")
    if catalog is not None:
        subs = load_subtitles(catalog)
        for old in out_dir.glob("izle-*.html"):
            old.unlink()
        for r in catalog.resources:
            if r.has_player:
                (out_dir / player_page(r)).write_text(
                    render_player(lmap, r, catalog, subs.get(r.id)), encoding="utf-8")
        if subs:
            (out_dir / "altyazi").mkdir(exist_ok=True)
            for rid in subs:
                (out_dir / "altyazi" / f"{rid}.tr.vtt").write_text(
                    subtitle_text(rid), encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return index
