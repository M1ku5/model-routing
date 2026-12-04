#!/usr/bin/env python3
"""Wylicza routing modeli z migawek benchmarków, kandydatów T3 i polityki.

Użycie:
  python3 -I route.py --snapshot S1.json [--snapshot S2.json ...] \
      --candidates candidates.json --policy policy.json \
      [--classes classes.json] --out-json routing.json --out-md routing.md

Format plików: SCHEMA.md obok SKILL.md. Tylko biblioteka standardowa.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CLASSES = os.path.join(HERE, "..", "classes.json")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def merge_snapshots(snaps):
    """Scala wiersze po (slug, variant); późniejsza migawka nadpisuje niepuste pola."""
    rows, sources, fetched = {}, [], []
    for s in snaps:
        sources.extend(s.get("sources", []))
        if s.get("fetched_at"):
            fetched.append(s["fetched_at"])
        for r in s.get("rows", []):
            key = (r["slug"], r.get("variant") or "default")
            cur = rows.setdefault(key, {"slug": r["slug"], "variant": key[1], "name": r.get("name"), "metrics": {}, "provenance": {}})
            if r.get("name"):
                cur["name"] = r["name"]
            for k, v in (r.get("metrics") or {}).items():
                if v is not None:
                    cur["metrics"][k] = v
                    cur["provenance"][k] = r.get("source")
    return rows, sources, (max(fetched) if fetched else None)


def specialty_multipliers(rows, slugs, metrics):
    """Siła modelu w specjalności względem jego indeksu ogólnego, znormalizowana do średniej 1.

    Metryki specjalistyczne AA podaje zwykle tylko dla wariantu nagłówkowego, więc liczymy
    proporcję specjalność / indeks na tym wariancie i przenosimy ją na wszystkie warianty modelu.
    """
    ratios = {}
    for slug in slugs:
        best = None
        for (s, _v), r in rows.items():
            if s != slug:
                continue
            m = r["metrics"]
            vals = [m[k] for k in metrics if m.get(k) is not None]
            if vals and m.get("intelligence"):
                cand = (sum(vals) / len(vals)) / m["intelligence"]
                best = cand if best is None else max(best, cand)
        if best is not None:
            ratios[slug] = best
    if not ratios:
        return {}
    mean = sum(ratios.values()) / len(ratios)
    return {s: r / mean for s, r in ratios.items()}


def allowed(c, policy):
    if c["model"] in policy.get("banned_models", []):
        return False, "model zakazany polityką"
    if (c.get("effort") or "") in policy.get("banned_efforts", []):
        return False, "wysiłek zakazany polityką"
    if c["provider"] in policy.get("excluded_providers", []):
        return False, "dostawca wykluczony polityką"
    for pat in policy.get("exclude", []):
        prov, _, mod = pat.partition(":")
        if (prov in ("*", c["provider"])) and (mod == "*" or (mod.endswith("*") and c["model"].startswith(mod[:-1])) or mod == c["model"]):
            return False, f"wykluczony wzorcem {pat}"
    return True, None


def describe(c):
    eff = f" `{c['effort']}`" if c.get("effort") else ""
    return f"{c['provider']} → {c['model']}{eff}"


def pick(pool, threshold):
    ok = [c for c in pool if c["quality"] >= threshold]
    if not ok:
        return None
    return sorted(ok, key=lambda c: (c["cost"], c.get("time") or 1e9, -c["quality"]))[0]


def slim(c):
    if c is None:
        return None
    return {k: c.get(k) for k in ("provider", "model", "effort", "effort_option", "family", "quality", "cost", "cost_usd", "time", "slug", "variant")}


def resolve_pin(pin, pool, skipped):
    """Przypięty wybór z polityki: kandydat z puli albo minimalny opis, gdy brak mu danych."""
    same = lambda c: c["provider"] == pin["provider"] and c["model"] == pin["model"] and (c.get("effort") or None) == (pin.get("effort") or None)
    match = next((c for c in pool if same(c)), None)
    if match:
        return {**slim(match), "pinned": True}, None
    why = next((c["reason"] for c in skipped if same(c)), "brak wśród kandydatów")
    return {**{k: pin.get(k) for k in ("provider", "model", "effort")}, "quality": None, "cost": None, "pinned": True}, why


def apply_pin(entry, key, pin, pool, skipped, notes, label):
    chosen, why = resolve_pin(pin, pool, skipped)
    bench = entry.get(key)
    if bench and (bench["provider"], bench["model"], bench.get("effort")) != (chosen["provider"], chosen["model"], chosen.get("effort")):
        notes.append(f"{label}: przypięty {describe(chosen)}, benchmark wskazuje {describe(bench)}")
    if why:
        notes.append(f"{label}: przypięty {describe(chosen)} — {why}")
    entry[key] = chosen


def plan_cost(cost_usd, provider, policy):
    """Koszt względem budżetu dostawcy: przy subskrypcjach USD API / cena planu (udział w limicie).

    Bez sekcji `subscriptions` zostaje surowy koszt w USD. Dostawca spoza listy dostaje
    `default_usd_month` (domyślnie najdroższy plan z listy), żeby nie wyglądał na darmowego.
    """
    subs = policy.get("subscriptions") or {}
    if not subs:
        return round(cost_usd, 2)
    usd = (subs.get(provider) or {}).get("usd_month") or policy.get("default_usd_month") or max(v.get("usd_month", 0) for v in subs.values())
    return round(cost_usd / usd, 2)


def route(rows, candidates, policy, classes):
    joined, skipped = [], []
    for c in candidates:
        ok, why = allowed(c, policy)
        if not ok:
            skipped.append({**c, "reason": why})
            continue
        r = rows.get((c.get("slug"), c.get("variant") or "default"))
        if r is None:
            skipped.append({**c, "reason": "brak wiersza w migawkach"})
            continue
        m = r["metrics"]
        cost = m["output_tokens_m"] * m["price_out"] if m.get("output_tokens_m") is not None and m.get("price_out") is not None else None
        if m.get("intelligence") is None or cost is None:
            skipped.append({**c, "reason": "brak indeksu lub kosztu (tokeny wyjścia × cena wyjścia)"})
            continue
        joined.append({**c, "intelligence": m["intelligence"], "cost_usd": round(cost, 2),
                       "cost": plan_cost(cost, c["provider"], policy), "time": m.get("time_per_task_min")})

    pref = policy.get("primary_family")
    out = {}
    families = sorted({c["family"] for c in joined})
    for name, cls in classes.items():
        ov = policy.get("classes", {}).get(name, {})
        cls = {**cls, **ov}
        mult = specialty_multipliers(rows, {c["slug"] for c in joined}, cls.get("specialty", []))
        w = cls.get("specialty_weight", 0)
        pool = []
        for c in joined:
            q = c["intelligence"] * (mult.get(c["slug"], 1.0) ** w)
            pool.append({**c, "quality": round(q, 2)})
        if not pool:
            out[name] = {"label": cls.get("label"), "notes": ["brak kandydatów z danymi"]}
            continue
        best = max(c["quality"] for c in pool)
        thr = round(best * cls["min_quality_ratio"], 2)
        notes = [f"brak metryk specjalistycznych dla: {s}" for s in sorted({c['slug'] for c in pool} - set(mult))] if cls.get("specialty") else []
        entry = {"label": cls.get("label"), "best_quality": best, "threshold": thr, "notes": notes}
        if cls.get("cross_family"):
            entry["by_author_family"] = {}
            for fam in families:
                p = pick([c for c in pool if c["family"] != fam], thr)
                entry["by_author_family"][fam] = slim(p)
            for fam, pin in policy.get("pins", {}).get(name, {}).items():
                apply_pin(entry["by_author_family"], fam, pin, pool, skipped, notes, f"autor {fam}")
        else:
            unconstrained = pick(pool, thr)
            primary = pick([c for c in pool if c["family"] == pref], thr) if pref else unconstrained
            if pref and primary is None:
                notes.append(f"rodzina preferowana '{pref}' nie spełnia progu — użyto najlepszego ogólnie")
                primary = unconstrained
            others = [c for c in pool if primary and c["family"] != primary["family"]]
            fallback = pick(others, thr)
            if fallback is None and others:
                fallback = max(others, key=lambda c: (c["quality"], -c["cost"]))
                notes.append(f"zapas poniżej progu: {describe(fallback)} (q {fallback['quality']})")
            entry.update(primary=slim(primary), fallback=slim(fallback), unconstrained=slim(unconstrained))
            for key in ("primary", "fallback"):
                pin = policy.get("pins", {}).get(name, {}).get(key)
                if pin:
                    apply_pin(entry, key, pin, pool, skipped, notes, key)
        out[name] = entry
    return out, skipped


def summary_line(result):
    parts = []
    for name, e in result.items():
        if "primary" in e and e["primary"]:
            fb = f" (zapas {describe(e['fallback'])})" if e.get("fallback") else ""
            parts.append(f"{name}: {describe(e['primary'])}{fb}")
        elif "by_author_family" in e:
            rv = ", ".join(f"kod {f} → {describe(c)}" for f, c in e["by_author_family"].items() if c)
            parts.append(f"{name}: {rv}")
    return "; ".join(parts)


def to_md(doc):
    L = [f"# Routing modeli", "",
         f"Wygenerowano {doc['generated_at']} z migawek z {doc['snapshot_fetched_at']}. "
         "Dane benchmarków: [Artificial Analysis](https://artificialanalysis.ai) (wymagana atrybucja).", "",
         "Jakość = indeks inteligencji wariantu × siła modelu w specjalności klasy; koszt = tokeny wyjścia "
         "przy przebiegu indeksu × cena wyjścia (USD API), a przy subskrypcjach podzielony przez cenę planu "
         "dostawcy (`k` = udział w limicie, porównywalny między dostawcami). Wybór: najtańszy kandydat "
         "z jakością ≥ próg klasy. 📌 = wybór przypięty polityką (decyzja użytkownika), mimo wskazań benchmarku.", "",
         "| Klasa | Próg | Pierwszy wybór | Zapas (inna rodzina) | Najlepszy bez preferencji rodziny |",
         "|---|---|---|---|---|"]
    def fmt(c):
        if not c:
            return "—"
        tag = " 📌" if c.get("pinned") else ""
        k = f", k {c['cost']}" if c.get("cost") != c.get("cost_usd") else ""
        data = f"q {c['quality']}, ${c['cost_usd']}{k}" if c.get("quality") is not None else "brak danych"
        return f"{describe(c)}{tag} ({data})"
    review_rows = []
    for name, e in doc["classes"].items():
        if "by_author_family" in e:
            for fam, c in e["by_author_family"].items():
                review_rows.append(f"| {name}: autor {fam} | {e['threshold']} | {fmt(c)} | — | — |")
            continue
        L.append(f"| {name} | {e.get('threshold', '—')} | {fmt(e.get('primary'))} | {fmt(e.get('fallback'))} | {fmt(e.get('unconstrained'))} |")
    L += review_rows
    if doc.get("subscriptions"):
        L += ["", "## Subskrypcje", ""] + [f"- `{p}`: {v.get('plan', '?')} ({v.get('usd_month')} USD/mies.)" + (f" — {v['role']}" if v.get("role") else "")
                                           for p, v in doc["subscriptions"].items()]
    pace = doc.get("pace") or {}
    if pace:
        L += ["", "## Tempo zużycia (stosuje hook limitów)", "",
              f"Zapas, gdy tydzień zużyty o ≥ {pace.get('headroom_points')} pkt mniej niż upłynęło czasu; ciasno, gdy o ≥ "
              f"{pace.get('tight_points')} pkt więcej.", ""]
        for mode, label in (("headroom", "zapas → podnieś"), ("tight", "ciasno → obniż")):
            for prov, ch in (pace.get(mode) or {}).items():
                for cls, c in ch.items():
                    L.append(f"- {prov}, {label}: {cls} → {describe(c)}" + (f" ({c['note']})" if c.get("note") else ""))
    notes = [f"- **{n}:** {x}" for n, e in doc["classes"].items() for x in e.get("notes", [])]
    if notes:
        L += ["", "## Uwagi", ""] + notes
    if doc["skipped"]:
        L += ["", "## Pominięci kandydaci", ""] + [f"- {describe(c)}: {c['reason']}" for c in doc["skipped"]]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", action="append", required=True)
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--policy", required=True)
    ap.add_argument("--classes", default=DEFAULT_CLASSES)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-md", required=True)
    a = ap.parse_args(argv)
    rows, sources, fetched = merge_snapshots([load(p) for p in a.snapshot])
    policy = load(a.policy)
    result, skipped = route(rows, load(a.candidates)["candidates"], policy, load(a.classes))
    doc = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "snapshot_fetched_at": fetched,
        "sources": sources,
        "policy": policy,
        "classes": result,
        "skipped": skipped,
        "subscriptions": policy.get("subscriptions"),
        "pace": policy.get("pace"),
        "limits": policy.get("limits"),
        "summary": summary_line(result),
    }
    with open(a.out_json, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    with open(a.out_md, "w", encoding="utf-8") as f:
        f.write(to_md(doc))
    print(doc["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
