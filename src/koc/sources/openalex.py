"""OpenAlex client: citation counts for written sources.

Network access happens only here. Responses are cached under
``data/cache/openalex/`` (git-ignored); tests inject a fake ``fetch``.
OpenAlex data is CC0. An API key, if any, is read from the
``OPENALEX_API_KEY`` environment variable and never stored. No contact email
or other personal data is sent.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from koc.resources import ROOT, Popularity, Resource

API = "https://api.openalex.org/works/"
DEFAULT_CACHE = ROOT / "data" / "cache" / "openalex"
FIELDS = "id,doi,display_name,publication_year,cited_by_count,cited_by_percentile_year"

Fetch = Callable[[str], dict]


def work_url(r: Resource) -> str | None:
    """API URL for a resource, from its DOI or OpenAlex id; None if it has neither."""
    if r.doi:
        key = "doi:" + r.doi.lower()
    elif r.openalex:
        key = r.openalex
    else:
        return None
    params = {"select": FIELDS}
    api_key = os.environ.get("OPENALEX_API_KEY")
    if api_key:
        params["api_key"] = api_key
    return API + urllib.parse.quote(key, safe=":/") + "?" + urllib.parse.urlencode(params)


def http_fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "koc-egitim-kocu/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def _cache_file(url: str, cache_dir: Path) -> Path:
    # the cache key ignores the API key so it never ends up in a file name
    public = url.split("&api_key=")[0]
    return cache_dir / (hashlib.sha256(public.encode()).hexdigest()[:24] + ".json")


def cached_fetch(url: str, *, fetch: Fetch = http_fetch,
                 cache_dir: Path = DEFAULT_CACHE, refresh: bool = False) -> dict:
    path = _cache_file(url, cache_dir)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch(url)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def popularity_for(r: Resource, *, fetch: Fetch = http_fetch, cache_dir: Path = DEFAULT_CACHE,
                   refresh: bool = False, now: datetime | None = None) -> Popularity | None:
    url = work_url(r)
    if url is None:
        return None
    data = cached_fetch(url, fetch=fetch, cache_dir=cache_dir, refresh=refresh)
    pct = (data.get("cited_by_percentile_year") or {}).get("min")
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    return Popularity(cited_by=int(data.get("cited_by_count") or 0),
                      percentile=int(pct) if pct is not None else None, fetched_at=stamp)


def snapshot(resources: list[Resource], **kw) -> dict[str, dict]:
    """Popularity of every resource that has a DOI or OpenAlex id, as JSON-ready dicts."""
    out = {}
    for r in resources:
        p = popularity_for(r, **kw)
        if p is not None:
            out[r.id] = {"cited_by": p.cited_by, "percentile": p.percentile,
                         "fetched_at": p.fetched_at, "source": "OpenAlex (CC0)"}
    return out
