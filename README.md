# Naniby — baza wiedzy

Wspólna baza wiedzy Naniby: dokumenty w Markdown, z których korzystają ludzie i asystenci AI (przez serwer MCP). Kod aplikacji jest osobno, w repo `yoomi`.

## Jak to jest ułożone

| Katalog | Co tam trafia | Status w front matter |
|---------|---------------|-----------------------|
| [`kanon/`](kanon/) | dokumenty zatwierdzone przez człowieka | `canonical` |
| [`robocze/`](robocze/) | szkice, nowe notatki, destylaty z rozmów z AI | `draft`, `unreviewed` |
| [`archiwum/`](archiwum/) | rzeczy nieaktualne, domyślnie poza wyszukiwaniem | `superseded`, `archive` |
| [`szablony/`](szablony/) | szablon nowego dokumentu | — |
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

## Wyszukiwarka i MCP

Stan na teraz: pilot. Opis, wyniki i polecenia są w [`pilot/README.md`](pilot/README.md). Wymagania biznesowe opisuje BRD v0.2.
