# Naniby — baza wiedzy

Wspólna baza wiedzy Naniby: dokumenty w Markdown, z których korzystają ludzie i asystenci AI (przez serwer MCP). Kod aplikacji jest osobno, w repo `yoomi`.

## Jak to jest ułożone

| Katalog | Co tam trafia | Status w front matter |
|---------|---------------|-----------------------|
| [`STATE.md`](STATE.md) | bieżący stan prac: cel, kto co robi, blokery (każdy edytuje swoją sekcję) | — |
| [`kanon/`](kanon/) | dokumenty zatwierdzone przez człowieka | `canonical` |
| [`robocze/`](robocze/) | szkice, nowe notatki, destylaty z rozmów z AI | `draft`, `unreviewed` |
| [`archiwum/`](archiwum/) | rzeczy nieaktualne, domyślnie poza wyszukiwaniem | `superseded`, `archive` |
| [`metrics/`](metrics/) | dzienne zanonimizowane metryki z produkcji (tworzy eksporter, nie ręcznie) | `canonical` |
| [`szablony/`](szablony/) | szablon nowego dokumentu (`obsidian/` dla Obsidiana) | — |
| [`narzedzia/`](narzedzia/) | serwer MCP, doctor, indeksowanie (BRD v0.3/v0.4) | — |
| [`skroty/`](skroty/) | pliki do dwukliku: instalacja, doctor, indeks | — |
| [`pilot/`](pilot/) | skrypty i wyniki pilota wyszukiwarki (qmd + MCP) | — |

Każdy dokument zaczyna się od front matter (nagłówka YAML). Najprościej skopiować [`szablony/dokument.md`](szablony/dokument.md). Status i kategorię wpisz dwa razy: na górze i w bloku `qmd.metadata`, bo wyszukiwarka filtruje tylko po tym bloku.

Indeks wyszukiwania i modele AI są tylko na Twoim komputerze. Nie trafiają do Git (pilnuje tego `.gitignore`).

## Praca z GitHub Desktop (Windows i Mac)

**Pierwszy raz**

1. Zainstaluj GitHub Desktop: https://desktop.github.com i zaloguj się swoim kontem GitHub.
2. *File → Clone repository*, zakładka *GitHub.com*, wybierz `naniby-kb`, kliknij *Clone*.

**Codziennie**

1. Kliknij *Fetch origin* (u góry), a potem *Pull origin*, żeby mieć najnowsze zmiany.
2. Edytuj lub dodawaj pliki `.md` w dowolnym edytorze (np. VS Code albo Notatnik).
3. Wróć do GitHub Desktop. Po lewej zobaczysz zmienione pliki.
4. Na dole wpisz krótki opis zmiany i kliknij *Commit to main*.
5. Kliknij *Push origin*.

**Zasady**

- Nowy dokument zawsze do `robocze/` ze statusem `draft`.
- Do `kanon/` przenosi tylko człowiek, po przeczytaniu (zmień też status na `canonical`).
- Nieaktualny dokument przenieś do `archiwum/` i ustaw `superseded` (plus `superseded_by`) albo `archive`.
- Nazwy plików: małe litery, myślniki zamiast spacji, bez polskich znaków, np. `onboarding-rodzica.md`.

## Obsidian (opcjonalnie, wygodniejsza edycja)

Obsidian (https://obsidian.md, darmowy) to edytor, który pokazuje dokumenty, nagłówki jako formularz i graf powiązań `[[linków]]`. Synchronizacja dalej przez GitHub Desktop.

1. Zainstaluj Obsidiana. *Open folder as vault* i wskaż folder `naniby-kb` sklonowany przez GitHub Desktop. Ustawienia są już w repo (`.obsidian/`).
2. Nowy dokument: utwórz notatkę (trafi do `robocze/`) i nazwij ją jak plik, np. `onboarding-rodzica`. Potem paleta poleceń (Ctrl/Cmd+P) → *Templates: Insert template* → `notatka`, `decyzja` albo `specyfikacja`. Szablon wypełni id i daty.
3. Linki do innych dokumentów: `[[cennik]]`. Graf: ikona grafu po lewej.
4. Zapis do GitHuba jak zwykle: GitHub Desktop → Commit → Push origin.

Stan okna Obsidiana (`workspace*.json`) jest poza Git, żeby Mac i Windows się nie kłóciły.

## Wyszukiwarka i asystenci AI (MCP)

Serwer MCP daje asystentom AI wyszukiwanie w bazie, briefing zmian wspólnika (`whats_new`) i sprawdzanie archiwum (`check_historical_context`). Instalacja, diagnostyka (`doctor`) i opis: [`narzedzia/README.md`](narzedzia/README.md). Na Windowsie wystarczą dwukliki w `skroty/`: najpierw `instaluj.bat`, potem `doctor.bat`.

Wymagania biznesowe: [BRD v0.3](robocze/brd/brd-v0-3.md), [BRD v0.4](robocze/brd/brd-v0-4.md). Pilot wyszukiwarki: [`pilot/README.md`](pilot/README.md).
