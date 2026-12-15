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


NANIBY_CONSTRAINTS = """Kontekst Naniby.app (stałe ograniczenia):
- Interaktywne historie współtworzone przez dziecko 4+; użytkownik płacący to rodzic. Dzieci nie mają kont.
- Budżet: 0 PLN nowych kosztów stałych (infrastruktura, licencje, płatne API bez limitu darmowego).
- Dane dzieci i rodziców: RODO, minimalizacja danych, brak PII w repo wiedzy, `sensitive: true` = nie wysyłać do zewnętrznych usług.
- Ustalenia obowiązujące są w kanonie repo wiedzy; decyzje techniczne w ADR-ach repo kodu (kolekcja `kod`)."""


def _tools_note(code_available: bool) -> str:
    return "" if code_available else "\nKolekcja `kod` (ADR-y) nie jest skonfigurowana: zaznacz, że zgodności z ADR-ami nie sprawdzono."


def audit_architecture_and_cost(proposal: str, code_available: bool) -> str:
    return f"""Wciel się w pragmatycznego architekta Naniby.app i zaudytuj propozycję.
Propozycja: {proposal or "(z bieżącej rozmowy)"}

{NANIBY_CONSTRAINTS}{_tools_note(code_available)}

Kroki:
1. Wywołaj `search` z collections ["kod"] (ADR-y: infrastruktura, baza, kolejki, AI) i ["kanon"] dla tematu propozycji. Wywołaj `check_historical_context`: czy podobne rozwiązanie już odrzucono.
2. Koszt: wypisz każdy element, który może kosztować (hosting, baza, API modeli, storage, e-mail, monitoring). Dla każdego podaj darmowy limit, przewidywane zużycie przy 100 i 10 000 rodzin oraz koszt po przekroczeniu. Ocena: mieści się w 0 PLN / ryzyko / nie mieści się.
3. Wydajność: wąskie gardła, zachowanie na CPU bez GPU, czasy odpowiedzi dla dziecka (cierpliwość 4-latka).
4. Zgodność z ADR-ami: dla każdego dotkniętego ADR podaj id i czy propozycja go łamie. Łamanie ADR wymaga nowego ADR i zgody obu założycieli.
5. Werdykt: AKCEPTUJ / AKCEPTUJ Z ZMIANAMI / ODRZUĆ, z maks. 5 konkretnymi zmianami. Prostsza alternatywa w 0 PLN, jeśli istnieje.
Bądź konkretny i sceptyczny; nie chwal bez powodu."""


def audit_security_and_privacy(spec: str, code_available: bool) -> str:
    return f"""Wciel się w recenzenta bezpieczeństwa i prywatności Naniby.app (produkt dla dzieci) i zaudytuj specyfikację lub plan.
Przedmiot: {spec or "(z bieżącej rozmowy albo dokument wskazany przez użytkownika: pobierz go przez get_document)"}

{NANIBY_CONSTRAINTS}{_tools_note(code_available)}

Kroki:
1. Pobierz dokument (`get_document`), jeśli wskazano plik. Sprawdź `search` w kanonie i w `kod` (ADR-y o autoryzacji, danych, logach).
2. Dane: wypisz każde pole danych osobowych (rodzic, dziecko, głos/nagrania, treści historii, urządzenie, IP). Dla każdego: cel, podstawa prawna (RODO), retencja, kto ma dostęp, czy trafia do zewnętrznych usług (modele AI, analityka) i czy jest tam zanonimizowane.
3. Autoryzacja: jak rodzic się uwierzytelnia, czy dziecko może zrobić coś bez rodzica (zakupy, udostępnianie, kontakt z obcymi), wycieki między kontami rodzin, IDOR, tokeny w URL-ach i logach.
4. Treści AI dla dzieci: filtrowanie, prompt injection przez dane wejściowe dziecka, przechowywanie rozmów.
5. Reguły projektu: dokumenty `sensitive: true` i zakaz PII w `metrics/` i `feedback/`. Czy plan ich przestrzega?
6. Wynik: tabela | Ryzyko | Waga (krytyczne/wysokie/średnie/niskie) | Gdzie | Poprawka |, potem lista pytań do założycieli. Krytyczne zawsze na górze."""


def challenge_product_hypothesis(hypothesis: str, has_metrics: bool, has_feedback: bool) -> str:
    sources = []
    sources.append("`search` z collections [\"metrics\"] (liczby z produkcji)" if has_metrics else "metryki: brak danych w metrics/ (produkcja jeszcze nie ruszyła), powiedz to wprost")
    sources.append("feedback/ (zgłoszenia użytkowników)" if has_feedback else "feedback: kolekcja jeszcze nie istnieje (etap 3.4 po starcie produkcji)")
    return f"""Zagraj adwokata diabła wobec hipotezy produktowej Naniby.app, zanim powstanie pierwsza linia kodu.
Hipoteza: {hypothesis or "(z bieżącej rozmowy)"}

{NANIBY_CONSTRAINTS}

Źródła: `check_historical_context` (odrzucone pomysły), `search` w kanonie (obecne założenia), {"; ".join(sources)}.

Kroki:
1. Rozbij hipotezę na założenia (kto, jaki problem, jakie zachowanie, jaka miara sukcesu).
2. Dla każdego założenia: co je potwierdza, a co mu przeczy w archiwum, kanonie i danych. Cytuj dokumenty (ścieżka) i liczby.
3. Najmocniejszy kontrargument w 3 zdaniach i scenariusz, w którym funkcja szkodzi (dziecku, rodzicowi, kosztom, zaufaniu).
4. Najtańszy test hipotezy (bez kodu albo z minimalnym kodem) i liczba, która ją obali.
5. Werdykt: BUDUJ / NAJPIERW TEST / NIE BUDUJ, z uzasadnieniem.
Nie łagodź wniosków; celem jest znaleźć słabe punkty."""
