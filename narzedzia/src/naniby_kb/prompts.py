"""Szablony promptów MCP (FR-04.7 log_decision, FR-04.8 check_code_impact)."""
from __future__ import annotations

import datetime as dt

DECISION_SKELETON = """---
id: "{slug}"
title: "Decyzja: <krótko>"
created: "{today}"
updated: "{today}"
author: "{author}"
category: decision
summary: "<jedno zdanie: co postanowiliśmy>"
status: draft
superseded_by: ""
reason: ""
---

# Decyzja: <krótko>

## Kontekst

## Decyzja

## Konsekwencje

## Odrzucone opcje

## Źródło

Rozmowa z AI z {today}; konflikty sprawdzone w kanonie: <lista id albo „brak”>."""


def log_decision(topic: str, author: str, today: dt.date | None = None) -> str:
    day = (today or dt.date.today()).isoformat()
    return f"""Zapisz ustalenia z tej rozmowy jako notatkę decyzyjną w bazie wiedzy Naniby.
Temat: {topic or "(ustal z rozmowy)"}

Kroki:
1. Wypisz dla siebie ustalenia z bieżącej rozmowy: co postanowiono, dlaczego, jakie opcje odrzucono. Pomiń luźne pomysły bez decyzji. Jeśli nie ma żadnej decyzji, powiedz to użytkownikowi i zakończ.
2. Sprawdź konflikty: wywołaj `search` (collections ["kanon"]) z 2–3 zapytaniami o kluczowe liczby, limity, ceny i założenia z decyzji. Dla każdego trafienia porównaj treść z decyzją.
3. Sprawdź historię: wywołaj `check_historical_context` z istotą decyzji. Jeśli podobny pomysł był odrzucony, napisz to wprost w sekcji Kontekst i podaj powód.
4. Jeśli decyzja zmienia dokument z kanonu, NIE edytuj go w tej notatce: wymień jego id w sekcji Konsekwencje („do aktualizacji: <id>”).
5. Zbuduj dokument według szkieletu poniżej. Maksymalnie jedna strona A4 (ok. 400 słów), konkretnie, bez lania wody, po polsku. id = nazwa pliku: małe litery, cyfry, myślniki, bez polskich znaków.
6. Pokaż użytkownikowi gotową notatkę i listę wykrytych konfliktów. Po jego akceptacji wywołaj `propose_note` z:
   - path: "robocze/decyzje/<id>.md"
   - content: cały dokument
   - topic: krótki temat (do nazwy gałęzi)
   - description: 2–3 zdania do opisu PR, w tym konflikty z kanonem.
7. Podaj użytkownikowi gałąź i link do utworzenia PR (compare_url). Nie scalaj niczego sam.

Szkielet:
```markdown
{DECISION_SKELETON.format(slug="<id>", today=day, author=author or "<imię>")}
```"""


def check_code_impact(change: str, code_available: bool) -> str:
    code_note = (
        "Dokumentacja techniczna repozytorium kodu jest w kolekcji `kod` narzędzia `search` "
        "(ADR-y z .ai/decisions i specyfikacje z docs/). Pełny plik: `get_document` z repo=\"kod\"."
        if code_available
        else "UWAGA: kolekcja `kod` nie jest skonfigurowana (brak CODE_REPO_PATH w konfiguracji serwera). "
        "Powiedz to użytkownikowi i oprzyj analizę tylko na tym, co wiesz z rozmowy; zaznacz, że lista modułów jest niepełna."
    )
    return f"""Oceń wpływ zmiany w specyfikacji biznesowej na kod aplikacji Naniby (repo yoomi).
Zmiana: {change or "(ustal z rozmowy albo z dokumentu wskazanego przez użytkownika)"}

{code_note}

Kroki:
1. Ustal, czego dokładnie dotyczy zmiana. Jeśli to dokument z repo wiedzy, pobierz go przez `get_document` i porównaj z poprzednią wersją z rozmowy lub z `whats_new`.
2. Wywołaj `search` z collections ["kod"] dla 3–5 zapytań: nazwy funkcji produktu, encje danych, limity i ceny, ekrany. Używaj też słów kluczowych po angielsku (kod i ADR-y bywają po angielsku).
3. Dla trafień przeczytaj odpowiednie fragmenty (`get_document`, repo="kod") i ustal, które moduły, API, tabele, ekrany lub ADR-y przestają się zgadzać.
4. Odpowiedz tabelą: | Obszar / plik w yoomi | Co się zmienia | Pewność (wysoka/średnia/niska) | Uzasadnienie (cytat lub id dokumentu) |.
5. Na końcu: ADR-y do aktualizacji lub nowy ADR, ryzyka migracji danych, pytania do założycieli.
Nie zmieniaj kodu ani dokumentów; to tylko analiza."""


def handoff() -> str:
    return """Przygotuj przekazanie pałeczki (handoff) dla drugiego założyciela Naniby.

1. Wywołaj narzędzie `handoff` bez section_text. Dostaniesz moje commity z 24 h (repo wiedzy i repo kodu) i obecną treść mojej sekcji w STATE.md.
2. Uzupełnij to tym, co wiesz z tej rozmowy (rzeczy niezacommitowane, decyzje, plany).
3. Napisz nową treść mojej sekcji jako krótką listę, maks. 12 punktów:
   - **Zrobione:** …
   - **W toku:** …
   - **Następne:** …
   - **Potrzebuję od wspólnika:** … (tylko jeśli coś jest)
   Konkretnie, z nazwami plików, PR lub ekranów. Bez powtarzania commitów jeden do jednego.
4. Pokaż mi treść. Po akceptacji wywołaj `handoff` z section_text. Zmieni się tylko moja sekcja.
5. Na koniec daj 3–5 zdań briefingu dla wspólnika (do wklejenia na czat), w tym blokery i decyzje czekające na niego.
Jeśli pojawił się nowy bloker albo decyzja do podjęcia, powiedz, że trzeba go dopisać do sekcji „Blokery i Decyzje” (tę sekcję edytuje człowiek)."""
