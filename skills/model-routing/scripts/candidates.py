#!/usr/bin/env python3
"""Zamienia wynik T3 `orchestrator_capabilities` na listę kandydatów (dostawca × model × wysiłek).

Użycie:
  python3 -I candidates.py --capabilities capabilities.json [--aliases aliases.json] --out candidates.json

Każdy kandydat dostaje `slug` (strona modelu w Artificial Analysis), `variant` (wysiłek) i `family`
(rodzina modeli do przeglądu krzyżowego). Slug zgadujemy z id modelu (kropki → myślniki, bez
prefiksu dostawcy); wyjątki i poprawki idą do aliases.json: {"<provider>:<model>": {"slug": ..., "family": ...}}.
Wypisuje kandydatów bez pewnego dopasowania, żeby agent je sprawdził.
"""
import argparse
import json
import sys

EFFORT_OPTIONS = ("effort", "reasoningEffort", "thinking_level", "thinking", "variant")
AA_VARIANTS = {"low", "medium", "high", "xhigh", "max"}
FAMILIES = [  # (prefiks id modelu, rodzina) — pierwszy pasujący wygrywa
    ("claude", "anthropic"), ("gpt-oss", "openai"), ("gpt", "openai"),
    ("gemini", "google"), ("mistral", "mistral"), ("glm", "zhipu"), ("zai-glm", "zhipu"),
    ("deepseek", "deepseek"), ("kimi", "moonshot"), ("qwen", "alibaba"), ("grok", "xai"),
]


def family_of(model_id):
    mid = model_id.split("/")[-1].lower()
    for prefix, fam in FAMILIES:
        if mid.startswith(prefix):
            return fam
    return None


def guess_slug(model_id):
    mid = model_id.split("/")[-1].lower().split(":")[0]
    return mid.replace(".", "-")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--capabilities", required=True)
    ap.add_argument("--aliases")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    caps = json.load(open(a.capabilities, encoding="utf-8"))
    aliases = json.load(open(a.aliases, encoding="utf-8")) if a.aliases else {}
    out, unsure = [], []
    for p in caps.get("providers", []):
        if not p.get("canRunChildTask"):
            continue
        prov = p["providerInstanceId"]
        for m in p.get("models", []):
            key = f"{prov}:{m['id']}"
            al = aliases.get(key, {})
            if al.get("skip"):
                continue
            opt = next((o for o in m.get("options", []) if o["id"] in EFFORT_OPTIONS), None)
            efforts = [v for v in (opt["values"] if opt else [None]) if v is None or str(v).lower() in AA_VARIANTS]
            fam = al.get("family") or family_of(m["id"])
            slug = al.get("slug") or guess_slug(m["id"])
            if "slug" not in al or fam is None:
                unsure.append(key)
            for e in efforts:
                out.append({
                    "provider": prov, "model": m["id"], "label": m.get("label"),
                    "effort_option": opt["id"] if opt else None, "effort": e,
                    "slug": slug, "variant": (al.get("variants", {}).get(e or "default") or e or "default"),
                    "family": fam or "unknown",
                })
    json.dump({"candidates": out}, open(a.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"{len(out)} kandydatów; do sprawdzenia dopasowania (zgadnięty slug/rodzina): {', '.join(sorted(set(unsure))) or 'brak'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
