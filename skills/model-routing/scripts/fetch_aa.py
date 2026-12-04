#!/usr/bin/env python3
"""Pobiera listę modeli z Data API Artificial Analysis i zapisuje migawkę w formacie SCHEMA.md.

Użycie:
  python3 -I fetch_aa.py --out snapshot-aa-api.json [--raw raw.json] [--pro]

Klucz: zmienna AA_API_KEY albo plik ~/.config/model-routing/aa.key (nagłówek x-api-key).
Darmowy tier: GET /api/v2/language/models/free (indeksy nagłówkowe, ceny, wydajność; bez
wyników pojedynczych benchmarków i bez liczby tokenów — te uzupełnia migawka ze stron modeli).
Limit darmowy: 100 zapytań na okno 24 h, więc skrypt robi tylko tyle stron, ile trzeba.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = "https://artificialanalysis.ai/api/v2/language/models"
VARIANT_RE = re.compile(r"\((low|medium|high|xhigh|max)\b[^)]*\)", re.I)


def api_key():
    k = os.environ.get("AA_API_KEY")
    if k:
        return k.strip()
    p = os.path.expanduser("~/.config/model-routing/aa.key")
    if os.path.exists(p):
        return open(p, encoding="utf-8").read().strip()
    sys.exit("Brak klucza: ustaw AA_API_KEY albo zapisz go w ~/.config/model-routing/aa.key")


def get(url, key):
    req = urllib.request.Request(url, headers={"x-api-key": key, "Accept": "application/json", "User-Agent": "model-routing-skill"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            remaining = r.headers.get("X-RateLimit-Remaining")
            return json.load(r), remaining
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} dla {url}: {e.read()[:300]!r} (401 = zły klucz, 403 = tier nie obejmuje endpointu, 429 = limit)")


def variant_of(name, slug):
    m = VARIANT_RE.search(name or "")
    if m:
        return m.group(1).lower()
    for v in ("xhigh", "max", "high", "medium", "low"):
        if slug.endswith("-" + v):
            return v
    return "default"


def base_slug(slug, variant):
    return slug[: -(len(variant) + 1)] if variant != "default" and slug.endswith("-" + variant) else slug


def num(d, *path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d if isinstance(d, (int, float)) else None


def normalize(m):
    ev = m.get("evaluations") or {}
    slug = m.get("slug") or ""
    v = variant_of(m.get("name"), slug)
    tps = num(m, "performance_v3", "mean_output_tokens_per_second") or num(m, "performance", "median_output_tokens_per_second")
    tpt = num(m, "performance_v3", "time_per_task_seconds")
    return {
        "slug": base_slug(slug, v), "variant": v, "name": m.get("name"), "source": "aa-api",
        "metrics": {
            "intelligence": ev.get("artificial_analysis_intelligence_index"),
            "terminalbench": ev.get("terminalbench_v4_1"),
            "price_in": num(m, "pricing", "price_1m_input_tokens"),
            "price_out": num(m, "pricing", "price_1m_output_tokens"),
            "cost_per_task_usd": num(m, "artificial_analysis_intelligence_index_cost", "cost_per_task"),
            "tps": tps,
            "time_per_task_min": round(tpt / 60, 2) if tpt else None,
            "context_tokens": m.get("context_window_tokens"),
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw")
    ap.add_argument("--pro", action="store_true", help="endpoint /models (tier Pro) zamiast /models/free")
    a = ap.parse_args(argv)
    key = api_key()
    url = BASE if a.pro else BASE + "/free"
    page, data, raw, remaining = 1, [], [], None
    while True:
        body, remaining = get(f"{url}?page={page}", key)
        raw.append(body)
        data.extend(body.get("data", []))
        if not (body.get("pagination") or {}).get("has_more"):
            break
        page += 1
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    snap = {
        "fetched_at": now,
        "sources": [{"id": "aa-api", "url": url, "fetched_at": now, "tier": raw[0].get("tier") if raw else None,
                     "intelligence_index_version": raw[0].get("intelligence_index_version") if raw else None,
                     "attribution": "Artificial Analysis (https://artificialanalysis.ai)"}],
        "rows": [normalize(m) for m in data],
    }
    json.dump(snap, open(a.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    if a.raw:
        json.dump(raw, open(a.raw, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"{len(data)} modeli, stron: {page}, pozostało zapytań w oknie: {remaining}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
