---
name: model-routing
description: Pobiera aktualne benchmarki modeli (Artificial Analysis i inne) i na ich podstawie wylicza routing delegowania w T3 Code — który dostawca, model i wysiłek dla każdej klasy zadań, z zapasem i przeglądem innej rodziny.
disable-model-invocation: true
---

# Routing modeli z benchmarków

Wynik to **routing**: dla każdej klasy zadań (`classes.json`) pierwszy wybór, zapas z innej rodziny
i recenzent z innej rodziny niż autor. Liczby pochodzą z benchmarków, a **decyzje należą do
użytkownika**: skill przygotowuje propozycję i różnice, zapisuje dopiero po akceptacji.

Skrypty są w `scripts/` obok tego pliku (tylko biblioteka standardowa Pythona, uruchamiaj z `python3 -I`).
Formaty plików: [SCHEMA.md](SCHEMA.md). Źródła i sposób pobierania: [SOURCES.md](SOURCES.md).

## Kroki

1. **Katalog wyjścia i polityka.** Domyślnie `docs/agents/routing/` w bieżącym repo. Jeśli jest tam
   `policy.json`, pokaż go i zapytaj, czy nadal obowiązuje. Jeśli nie ma, ustal z użytkownikiem i zapisz:
   subskrypcje (plan i cena miesięczna każdego dostawcy — od nich zależy koszt), preferowana rodzina,
   zakazane modele i poziomy wysiłku, wykluczeni dostawcy (bez subskrypcji, dane projektu, darmowe chmury),
   korekty według tempa zużycia (`pace`), zmiany progów klas. Źródłem są istniejące reguły projektu (np.
   `docs/agents/delegowanie.md`) — zacytuj je zamiast pytać o to, co już tam jest.
   *Gotowe, gdy* `policy.json` istnieje i użytkownik go potwierdził.

2. **Kandydaci.** Wywołaj `orchestrator_capabilities` (T3) i zapisz wynik do `capabilities.json`, potem
   `scripts/candidates.py --capabilities capabilities.json [--aliases aliases.json] --out candidates.json`.
   Dla każdego klucza z listy „do sprawdzenia” potwierdź slug Artificial Analysis i rodzinę, a poprawki
   wpisz do `aliases.json` (modele bez odpowiednika: `"skip": true`). Uruchom ponownie.
   *Gotowe, gdy* lista „do sprawdzenia” zawiera tylko klucze świadomie potwierdzone w `aliases.json`.

3. **Benchmarki.** Według [SOURCES.md](SOURCES.md): API (`scripts/fetch_aa.py`, gdy jest klucz), potem
   strony modeli dla wszystkich slugów kandydatów, opcjonalnie źródła dodatkowe. Każde źródło → osobna
   migawka `snapshot-<źródło>-<RRRR-MM-DD>.json`. Wyrywkowo sprawdź 2–3 liczby z delegowanego pobrania w
   źródle, zanim na nich oprzesz routing.
   *Gotowe, gdy* każdy dozwolony kandydat ma w migawkach `intelligence`, `output_tokens_m` i `price_out`
   albo trafia do „Pominięci kandydaci” z powodem, który rozumiesz.

4. **Wyliczenie.**
   `scripts/route.py --snapshot … --candidates candidates.json --policy policy.json --out-json routing.json --out-md routing.md`
   (kolejne `--snapshot` nadpisują wcześniejsze; dodatkowe źródła podawaj na końcu).
   Model liczenia (jakość, koszt, progi) jest opisany w nagłówku `routing.md` — przeczytaj go, zanim
   zinterpretujesz wynik.

5. **Propozycja dla użytkownika.** Pokaż tabelę z `routing.md` i **różnice względem obecnych reguł**
   projektu: co się zmienia, dlaczego (liczby), gdzie preferencja rodziny kosztuje jakość lub limit
   (kolumna „bez preferencji rodziny”), których kandydatów pominięto z braku danych. Pytaj o każdą zmianę
   osobno, z rekomendacją. Wybory przypięte w `policy.json` (`pins`) to wcześniejsze decyzje użytkownika:
   pokaż, co mówi o nich nowa migawka, i zapytaj, czy nadal obowiązują.

6. **Zapis po akceptacji.** Decyzje odbiegające od wyniku benchmarku zapisz jako `pins` w `policy.json`
   i przelicz `route.py`. Zostaw `routing.json`, `routing.md`, migawki i `policy.json` w katalogu wyjścia,
   przenieś zaakceptowane wybory do dokumentu reguł delegowania projektu (tabela tierów) i wpisz datę
   migawki. Hook limitów: skopiuj `hooks/limits-context.sh` do `tools/hooks/` projektu i podepnij w
   `.claude/settings.json` pod `SessionStart`, `UserPromptSubmit` i `PostToolUse` (matcher
   `Agent|mcp__t3-code__delegate_task`); uruchom go raz ręcznie (`echo '{}' | bash tools/hooks/limits-context.sh`).
   *Gotowe, gdy* dokument reguł i `routing.json` mówią to samo, hook wypisuje linię z routingiem, a `routing.md`
   ma atrybucję Artificial Analysis.

## Kiedy odświeżać

Po premierze modelu u używanego dostawcy, po zmianie metodyki indeksu (strona AA pokazuje „Methodology
Updated”) albo gdy migawka ma ponad 30 dni (`snapshot_fetched_at` w `routing.json`).
