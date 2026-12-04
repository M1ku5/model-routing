# Źródła benchmarków

Każde źródło kończy się migawką w formacie `SCHEMA.md`. Wymóg Artificial Analysis: atrybucja w każdym
dokumencie z ich danymi (`routing.md` robi to sam).

## 1. Artificial Analysis Data API (pierwsze, gdy jest klucz)

`scripts/fetch_aa.py` → `snapshot-aa-api-<data>.json`.

- Endpoint darmowy `GET https://artificialanalysis.ai/api/v2/language/models/free`, nagłówek `x-api-key`,
  100 zapytań na stałe okno 24 h. Daje indeksy nagłówkowe, ceny i wydajność; **nie daje** wyników
  pojedynczych benchmarków ani liczby tokenów (te są w tierze Pro albo na stronach modeli).
- Brak klucza: użytkownik zakłada konto i klucz na https://artificialanalysis.ai/api-key-management-redirect.
  W T3 poproś o klucz przez `request_secret` z `delivery: "file"` i zapisz go do `~/.config/model-routing/aa.key`.
- Od 2026-12-10 pola `performance` zwracają `null` — skrypt czyta `performance_v3`. API v1 znika 2026-12-16.
- Dokumentacja: https://artificialanalysis.ai/data-api/docs (schemat: `/api/v2/openapi`).

## 2. Strony modeli Artificial Analysis (zawsze, dla kandydatów)

`https://artificialanalysis.ai/models/<slug>` pokazuje **wszystkie warianty wysiłku**: indeks, tokeny wyjścia
przy przebiegu indeksu, ceny, szybkość, czas na zadanie, a dla wariantu nagłówkowego Terminal-Bench,
FrontierCode i Omniscience. To jedyne darmowe źródło `output_tokens_m`, od którego zależy koszt.

Deleguj pobranie (tier „research faktów” z bieżącego routingu albo agent `web-fetch`), jeden agent na
kilka slugów, z poleceniem: zwróć wiersze dokładnie w formacie `SCHEMA.md`, `null` zamiast zgadywania,
URL każdego bloku. Zapisz jako `snapshot-aa-web-<data>.json`. Ruch trzymaj mały: tylko slugi kandydatów.

Strony zbiorcze do kontroli i do modeli spoza listy kandydatów:
- ranking: https://artificialanalysis.ai/leaderboards/models (warianty nagłówkowe, koszt na zadanie)
- benchmarki: https://artificialanalysis.ai/evaluations/terminalbench-4-1, https://artificialanalysis.ai/evaluations/frontiercode-2-0
  (slugi ewaluacji zmieniają się z wersjami — bierz linki ze strony indeksu
  https://artificialanalysis.ai/evaluations/artificial-analysis-intelligence-index)

## 3. Źródła dodatkowe (opcjonalne, tylko jako nowe klucze metryk)

Sprawdź, czy strona działa i co mierzy, zanim jej użyjesz; wynik zapisz jako osobną migawkę z własnym
kluczem metryki (np. `swebench_verified`, `lmarena_webdev`) i dodaj go do `specialty` klasy w polityce.
Kandydaci: oficjalny leaderboard Terminal-Bench (tbench.ai), SWE-bench (swebench.com), LMArena (lmarena.ai).
Nie mieszaj tego samego benchmarku z dwóch źródeł pod jednym kluczem.
