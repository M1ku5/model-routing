# model-routing

Skill Claude Code (`/model-routing`), który pobiera aktualne benchmarki modeli i na ich podstawie wylicza
**routing delegowania** w T3 Code: dla każdej klasy zadań (trudne, standardowe, proste, research faktów,
research z oceną, przegląd kodu) pierwszy wybór dostawcy, modelu i poziomu wysiłku, zapas z innej rodziny
i recenzenta z innej rodziny niż autor.

## Jak liczy

- **Kandydaci:** to, co T3 faktycznie udostępnia (`orchestrator_capabilities`), rozwinięte na poziomy wysiłku
  i odfiltrowane polityką projektu (`policy.json`: preferowana rodzina, zakazane modele/wysiłki, dostawcy).
- **Jakość:** indeks Artificial Analysis Intelligence Index danego wariantu × siła modelu w specjalności klasy
  (np. Terminal-Bench i FrontierCode dla kodu, Omniscience dla researchu).
- **Koszt:** tokeny wyjścia zużyte na przebieg indeksu × cena wyjścia, podzielone przez cenę planu subskrypcji
  dostawcy — udział w limicie, porównywalny między np. Claude Max i ChatGPT Plus.
- **Wybór:** najtańszy kandydat z jakością ≥ próg klasy (`classes.json`). Decyzje człowieka przypina się w
  polityce (`pins`) i przetrwają odświeżenie; `routing.md` pokazuje obok, co wskazałby benchmark.
- **Hook limitów** (`hooks/limits-context.sh`): w każdej turze wstawia do kontekstu limity subskrypcji z T3, tempo
  zużycia tygodnia i routing, a przy zapasie lub ciasnocie — korektę wysiłku z `pace`.

## Instalacja

Jako plugin:

```
/plugin marketplace add M1ku5/model-routing
/plugin install model-routing@model-routing
```

Albo lokalnie: `ln -s "$PWD/skills/model-routing" ~/.claude/skills/model-routing`.

## Struktura

- `skills/model-routing/SKILL.md`: kroki dla agenta
- `skills/model-routing/SOURCES.md`, `SCHEMA.md`: źródła benchmarków i formaty plików
- `skills/model-routing/classes.json`: domyślne klasy zadań i progi
- `skills/model-routing/scripts/`: `candidates.py`, `fetch_aa.py`, `route.py` (Python, tylko stdlib)
- `skills/model-routing/hooks/limits-context.sh`: szablon hooka limitów dla projektów
- testy: `python3 -I -m unittest discover -s skills/model-routing/tests`

Dane benchmarków: [Artificial Analysis](https://artificialanalysis.ai). Ich API wymaga atrybucji źródła.
