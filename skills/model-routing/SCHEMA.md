# Formaty plików

Wszystkie pliki leżą w katalogu wyjścia projektu (domyślnie `docs/agents/routing/`).

## Migawka benchmarków (`snapshot-<źródło>-<data>.json`)

```json
{
  "fetched_at": "2026-12-04T16:30:00Z",
  "sources": [{"id": "aa-web", "url": "https://artificialanalysis.ai/models/claude-opus-5-5", "fetched_at": "…", "attribution": "Artificial Analysis"}],
  "rows": [
    {"slug": "claude-opus-5-5", "variant": "high", "name": "Claude Opus 5.5 (High)", "source": "aa-web",
     "metrics": {"intelligence": 52, "output_tokens_m": 56.1, "price_in": 4, "price_out": 20,
                 "tps": 106, "time_per_task_min": 9.4,
                 "terminalbench": null, "frontiercode": null,
                 "omniscience_acc": null, "omniscience_nonhalluc": null, "cost_per_task_usd": null}}
  ]
}
```

- `slug`: slug strony modelu w Artificial Analysis, bez wariantu (`claude-opus-5-5`, `gpt-6-2-sol`).
- `variant`: `low` | `medium` | `high` | `xhigh` | `max` | `default` (model bez poziomów wysiłku).
- `metrics`: liczby albo `null`; nigdy nie zgaduj. Procenty jako liczby 0–100 (`59.1`, nie `0.591`).
  - `intelligence`: Artificial Analysis Intelligence Index wariantu.
  - `output_tokens_m`: miliony tokenów wyjścia zużyte na przebieg indeksu (podstawa kosztu).
  - `price_in`, `price_out`: USD za 1M tokenów.
  - `terminalbench`, `frontiercode`, `omniscience_acc`, `omniscience_nonhalluc`: wyniki pojedynczych
    benchmarków (zwykle tylko wariant nagłówkowy). Inne źródła mogą dodać własne klucze; użyj ich w
    `specialty` klasy.
- Kilka migawek scala `route.py`: późniejszy plik nadpisuje niepuste pola, a źródło każdego pola trafia do `provenance`.

## Kandydaci (`candidates.json`, z `scripts/candidates.py`)

```json
{"candidates": [{"provider": "claudeAgent", "model": "claude-opus-5-5", "effort_option": "effort",
                 "effort": "high", "slug": "claude-opus-5-5", "variant": "high", "family": "anthropic"}]}
```

`aliases.json` (opcjonalny, w katalogu wyjścia) poprawia zgadywanie:
`{"codex:gpt-6.2-sol": {"slug": "gpt-6-2-sol", "family": "openai"}, "antigravity:claude-sonnet-4-6": {"skip": true}}`.
Pole `variants` mapuje wartość wysiłku T3 na wariant AA, gdy nazwy się różnią (`{"variants": {"high": "xhigh"}}`).

## Polityka (`policy.json`)

```json
{
  "primary_family": "anthropic",
  "banned_models": ["claude-sonnet-5-5", "claude-fable-5-2"],
  "banned_efforts": ["max", "ultra", "ultracode", "ultrathink"],
  "excluded_providers": ["cursor"],
  "exclude": ["antigravity:claude-*", "opencode:*"],
  "classes": {"research_facts": {"min_quality_ratio": 0.5}},
  "pins": {"hard": {"primary": {"provider": "claudeAgent", "model": "claude-opus-5-5", "effort": "high"}}},
  "notes": "Dlaczego tak: decyzje użytkownika z datami."
}
```

`classes` nadpisuje pola z domyślnego `classes.json` skilla dla jednej klasy.

`subscriptions` (`{"claudeAgent": {"plan": "Claude Max 5x", "usd_month": 100, "role": "…"}}`) zmienia koszt na
udział w planie: koszt USD API / `usd_month` dostawcy (`k` w `routing.md`). Dostawca spoza listy dostaje
`default_usd_month` (domyślnie najdroższy plan), więc dostawców bez subskrypcji lepiej wykluczyć
(`excluded_providers`). Lista dostawców w `subscriptions` to też lista, którą śledzi hook limitów.

`limits` (`week_block` 85, `session_no_parallel` 80, `session_block` 100) i `pace` czyta hook:

```json
"pace": {"headroom_points": 20, "tight_points": 10,
         "headroom": {"claudeAgent": {"hard": {"provider": "claudeAgent", "model": "claude-opus-5-5", "effort": "xhigh"}}},
         "tight": {"codex": {"review": {"provider": "acpRegistry_mistral_vibe", "model": "mistral-large-4-0-3", "effort": "high", "note": "…"}}}}
```

Zapas (`headroom`) obowiązuje, gdy zużycie tygodnia jest o ≥ `headroom_points` pkt niższe niż odsetek tygodnia,
który minął; ciasno (`tight`), gdy o ≥ `tight_points` wyższe albo sesja przekracza `session_no_parallel`.

`pins` utrwala decyzje użytkownika, które mają przetrwać odświeżenie benchmarków. Klucze: klasa →
`primary` / `fallback` (klasy zwykłe) albo rodzina autora (klasa z `cross_family`), wartość:
`{"provider": "claudeAgent", "model": "claude-opus-5-5", "effort": "high"}`. `route.py` stawia przypięty
wybór, oznacza go `pinned: true` i zapisuje w `notes`, co wskazałby benchmark — to podstawa do rozmowy
przy następnym odświeżeniu, nie powód do samodzielnej zmiany.

## Routing (`routing.json`, `routing.md`, z `scripts/route.py`)

`routing.json` ma pola `generated_at`, `snapshot_fetched_at`, `sources`, `policy`, `classes`
(dla każdej klasy: `primary`, `fallback`, `unconstrained`, `threshold`, `notes`; dla klasy z `cross_family`:
`by_author_family`), `skipped`, kopie `subscriptions`, `limits`, `pace` z polityki i `summary` — jedną linię,
którą hook limitów wstawia do kontekstu.
