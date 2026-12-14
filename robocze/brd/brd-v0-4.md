---
id: "brd-v0-4"
title: "BRD v0.4: Most Egzekucyjny, Pamięć Robocza i Pętla Zwrotna z Produkcji dla Naniby.app"
created: "2026-12-15"
updated: "2026-12-15"
author: "Daniel"
category: spec
summary: "Wymagania biznesowe v0.4: prepare_dev_context, code_refs i wykrywanie dryfu kodu, STATE.md z handoff i get_current_focus, kolekcja metrics/ z walidacją PII, persony audytorskie."
status: draft
superseded_by: ""
depends_on: ["brd-v0-3"]
qmd:
  metadata:
    status: draft
    category: spec
---

# BRD v0.4: Most Egzekucyjny, Pamięć Robocza i Pętla Zwrotna z Produkcji dla Naniby.app

- **Data:** 2026-12-15
- **Autorzy:** Daniel & Co-founder (Naniby.app)
- **Status:** Draft do developmentu (kolejny etap po zamknięciu v0.3)
- **Budżet:** 0 PLN nowych kosztów infrastrukturalnych

> Uwaga do wdrożenia: repozytorium wiedzy nazywa się `naniby-kb` (w NFR-09 występuje robocza nazwa „naniby-docs”), repozytorium kodu to `yoomi`. Stan wdrożenia: [`narzedzia/README.md`](../../narzedzia/README.md).

## Podsumowanie zmian względem wersji 0.3

Podczas gdy v0.2 zbudowało pamięć (kuracja kanonu + wyszukiwanie lokalne), a v0.3 zamknęło pętlę współpracy (write-back przez AI, wykrywanie sprzeczności, briefingi zmian), wersja 0.4 przekształca bazę wiedzy w silnik egzekucji (Execution & Engineering Bridge).

Głównym celem v0.4 jest zlikwidowanie luki między dokumentacją produktową a repozytorium kodu aplikacji oraz wpięcie do ekosystemu MCP twardych danych z produkcji i bieżącego stanu sprintu.

| Obszar | Stan w v0.3 | Zmiana w v0.4 |
|---|---|---|
| Relacja Specyfikacja ↔ Kod | Jednokierunkowe sprawdzanie wpływu zmian (check_code_impact) i indeksowanie dokumentacji z repozytorium kodu read-only. | Dwukierunkowy most: generator pakietów kontekstu dla agentów kodujących (prepare_dev_context) oraz automatyczne wykrywanie dryfu kodu względem specyfikacji (Code-to-Docs Drift). |
| Pamięć krótkotrwała (Stan bieżący) | Brak warstwy bieżącego postępu; wiedza dzieli się tylko na trwały kanon/, robocze/ i archiwum/. | Wprowadzenie żywej pamięci sprintu (STATE.md / active-sprint/) oraz mechanizmu przekazywania pałeczki między założycielami (handoff). |
| Dane z produkcji (Metryki) | Przygotowane miejsce na jakościowy feedback użytkowników (feedback/). | Wpięcie ilościowych danych z produkcji (metrics/): automatyczne, zanonimizowane zrzuty analityczne łączące wizję z kanon/ z realnym zachowaniem użytkowników. |
| Tryby pracy AI (Role) | Uniwersalne narzędzia odczytu i zapisu decyzji. | Wyspecjalizowane persony audytorskie w MCP (Security Reviewer, Pricing Strategist, UX Auditor) wymuszające kontekst ograniczeń Naniby.app. |

## 1. Cel biznesowy i kontekst

Na etapie v0.4 zespół posiada już ustrukturyzowaną wiedzę i zautomatyzowane przepływy dokumentacyjne. Wąskim gardłem staje się prędkość dowożenia kodu bez utraty spójności oraz podejmowanie decyzji rozwojowych w oparciu o realne dane z działającej aplikacji.

Wersja 0.4 ma sprawić, że:

- Rozpoczęcie implementacji nowej funkcji przez agenta AI (Claude Code / Cursor) nie wymaga ręcznego zbierania kontekstu z dziesiątek plików.
- Zmiana w kodzie aplikacji (np. modyfikacja API, schematu bazy lub logiki biznesowej) nie powoduje cichego starzenia się dokumentacji w kanon/.
- Obaj założyciele mają ciągłą świadomość bieżącego stanu prac technicznych i produktowych (pamięć robocza) bez konieczności odbywania długich spotkań statusowych.
- Planowanie kolejnych iteracji produktu łączy założenia biznesowe z twardymi metrykami z produkcji.

Mierniki sukcesu v0.4:

- Minimum 80% zadań implementacyjnych w Claude Code / Cursor startuje z użyciem wygenerowanego pakietu prepare_dev_context.
- 100% istotnych zmian w kluczowych katalogach repozytorium kodu (schemat DB, API, konfiguracja planów) wyzwala alert dryfu dokumentacji w ciągu 24h.
- Czas przekazania kontekstu pracy między założycielami na koniec/początek dnia (handoff) wynosi poniżej 3 minut.
- Dodatkowy koszt miesięczny: 0 PLN.

## 2. Zakres projektu (Scope)

W zakresie (v0.4):

- **Spec-to-Task Engine:** Narzędzie MCP agregujące specyfikacje biznesowe, ADR-y techniczne i kontekst historyczny w jeden skompresowany brief implementacyjny dla agentów kodujących.
- **Code-to-Docs Drift Detection:** Automatyczna detekcja rozjazdów między repozytorium kodu aplikacji a repozytorium wiedzy (GitHub Actions / lokalny skrypt).
- **Shared Working Memory:** Warstwa bieżącego stanu prac (STATE.md) i workflow przekazywania zmian (handoff).
- **Product Telemetry Bridge:** Kolekcja metrics/ zasilana automatycznymi, zanonimizowanymi raportami z produkcji.
- **Domain Personas (MCP Prompts):** Zestaw wyspecjalizowanych promptów audytorskich osadzonych w kontekście Naniby.app.

Poza zakresem:

- Autonomiczne pisanie i mergowanie kodu produkcyjnego przez agentów bez przeglądu (Code Review) przez założyciela.
- Przechowywanie surowych danych osobowych (PII) użytkowników w repozytorium wiedzy (metryki i feedback muszą być zagregowane/zanonimizowane przed zapisem).
- Płatne narzędzia APM / BI / chmurowe hurtownie danych.

## 3. Wymagania funkcjonalne (FR)

Priorytety dla etapu v0.4: M (Must – kluczowe dla mostu egzekucyjnego), S (Should – wysoka wartość po starcie produkcji), C (Could – optymalizacje zaawansowane).

### FR-06: Most Egzekucyjny (Spec-to-Code & Code-to-Docs)

| ID | Wymaganie | Priorytet |
|---|---|---|
| FR-06.1 | Narzędzie MCP prepare_dev_context(feature_topic): Pobiera dla wskazanego tematu: (1) powiązane dokumenty canonical z repozytorium wiedzy, (2) relevantne ADR-y i specyfikacje techniczne z repozytorium kodu, (3) ostrzeżenia o wcześniejszych nieudanych próbach z archiwum/ (superseded). Zwraca ustrukturyzowany Implementation Brief wraz z listą rekomendowanych plików kodu do modyfikacji. | M |
| FR-06.2 | Mapowanie Kodeks ↔ Kanon (code_refs w YAML): Rozszerzenie opcjonalnych metadanych YAML w dokumentach canonical o pole code_refs: [ścieżki/do/plików/w/repo/kodu], wiążące specyfikację biznesową z konkretnymi modułami aplikacji. | M |
| FR-06.3 | Detektor dryfu kodu (Code-to-Docs Drift): Mechanizm (GitHub Action w repozytorium kodu lub lokalny skrypt uruchamiany cyklicznie) monitorujący zmiany w plikach zdefiniowanych w code_refs (np. migracje DB, definicje endpointów, limity w kodzie). Wykrycie zmiany automatycznie otwiera Issue/PR w repozytorium wiedzy lub ustawia needs_review: true w powiązanym dokumencie canonical. | M |

### FR-07: Wspólna Pamięć Robocza (Shared State & Handoff)

| ID | Wymaganie | Priorytet |
|---|---|---|
| FR-07.1 | Plik stanu bieżącego (STATE.md): Dedykowany, żywy dokument w katalogu głównym repozytorium wiedzy (indeksowany z najwyższym priorytetem), przechowujący aktualny cel sprintu, aktywne zadania obu założycieli, bieżące blokery oraz listę oczekujących decyzji. | M |
| FR-07.2 | Narzędzie / Prompt MCP handoff: Analizuje ostatnie commity użytkownika (zarówno z repozytorium wiedzy, jak i repozytorium kodu z ostatnich 24h), aktualizuje sekcję postępu w STATE.md (przez branch/PR lub bezpośredni commit do pliku stanu) i generuje zwięzłe podsumowanie dla drugiego założyciela. | M |
| FR-07.3 | Narzędzie MCP get_current_focus: Szybkie narzędzie pozwalające agentowi AI na starcie dowolnej sesji pobrać STATE.md oraz otwarte flagi needs_review: true, aby osadzić rozmowę w bieżącym kontekście operacyjnym. | S |

### FR-08: Pętla Zwrotna z Produkcji (Telemetry & Analytics)

| ID | Wymaganie | Priorytet |
|---|---|---|
| FR-08.1 | Kolekcja metrics/ (Read-Only): Osobna kolekcja w indeksie przechowująca cykliczne zrzuty metryk produktowych w formacie Markdown (tabele z dziennymi/tygodniowymi agregatami: aktywność, konwersja w lejku, błędy, zużycie zasobów). | S |
| FR-08.2 | Pipeline eksportu metryk (0 PLN): Lekki skrypt (uruchamiany przez darmowy GitHub Actions cron lub lokalnie) odpytujący bazę/logi aplikacji o zanonimizowane agregaty i zapisujący plik metrics/YYYY-MM-DD-summary.md bez danych osobowych (PII). | S |
| FR-08.3 | Narzędzie MCP analyze_product_signal(topic): Łączy dla zadanego obszaru produktu dane z trzech źródeł jednocześnie: założenia z kanon/, zgłoszenia z feedback/ (v0.3) oraz twarde liczby z metrics/. | C |

### FR-09: Wyspecjalizowane Persony Audytorskie (MCP Prompts)

| ID | Prompt MCP | Zachowanie | Priorytet |
|---|---|---|---|
| FR-09.1 | audit_architecture_and_cost | Wciela się w rolę pragmatycznego architekta: weryfikuje proponowane rozwiązanie pod kątem twardego limitu 0 PLN kosztów stałych, wydajności oraz zgodności z istniejącymi ADR-ami. | S |
| FR-09.2 | audit_security_and_privacy | Przegląda specyfikację lub plan funkcji pod kątem wycieku danych (PII), bezpieczeństwa autoryzacji oraz zgodności z regułami sensitive określonymi w projekcie. | S |
| FR-09.3 | challenge_product_hypothesis | Łączy rolę Devil's Advocate (historia z archiwum/) z danymi z metrics/ i feedback/, kwestionując założenia nowej funkcji przed napisaniem pierwszej linii kodu. | C |

## 4. Wymagania niefunkcjonalne (NFR)

Zachowane zostają wszystkie wymagania z wersji 0.2 oraz 0.3, z następującymi uzupełnieniami dla v0.4:

| ID | Wymaganie | Próg i pomiar |
|---|---|---|
| NFR-01c Koszty integracji z kodem i produkcją | Skrypty zbierające metryki oraz akcje wykrywające dryf kodu muszą mieścić się w darmowych limitach GitHub Actions (2000 min/mies.) oraz darmowych limitach odczytu bazy/analityki aplikacji. | 0 PLN dodatkowych kosztów miesięcznych. |
| NFR-02c Wydajność agregacji kontekstu | Wywołanie prepare_dev_context (agregacja z 3 kolekcji: kanon, kod, archiwum) musi dostarczać zwięzły pakiet bez przepełniania okna kontekstowego klienta AI. | Czas odpowiedzi p95 ≤ 5 s; rozmiar wyjściowego briefu ≤ 4000 tokenów. |
| NFR-03c Anonimizacja danych produkcyjnych | Żaden plik w kolekcji metrics/ ani feedback/ nie może zawierać adresów e-mail, ID użytkowników umożliwiających identyfikację, adresów IP ani tokenów. | 100% danych zagregowanych; walidacja regexem w pre-commit / CI przed zapisem do repozytorium. |
| NFR-09 Izolacja repozytoriów | Repozytorium wiedzy (naniby-docs) oraz repozytorium kodu aplikacji pozostają odrębnymi bytami Git. Komunikacja między nimi odbywa się wyłącznie przez jawne referencje (code_refs) i zdarzenia CI/MCP. | Brak twardego sprzężenia (submodules) utrudniającego codzienną pracę na Windows/macOS. |

## 5. Architektura rozszerzeń v0.4

System rozwija warstwę cienkiego serwera MCP (FastMCP) i automatyzacji Git z wersji 0.3:

- **Multi-Repo Context Aggregator (w serwerze MCP):**
  - Serwer MCP utrzymuje dwie lokalne ścieżki skonfigurowane w zmiennych środowiskowych (DOCS_REPO_PATH oraz CODE_REPO_PATH).
  - Narzędzie prepare_dev_context odpytuje indeks wiedzy (kanon/ i archiwum/) oraz lokalne pliki/indeks repozytorium kodu, składając jeden ustrukturyzowany dokument Markdown gotowy do przekazania agentowi wykonawczemu.
- **Cross-Repo Drift Detector (GitHub Actions / Webhook):**
  - W repozytorium kodu działa lekki workflow notify-docs-drift.yml uruchamiany przy merge do main.
  - Skrypt pobiera listę zmienionych plików (git diff --name-only), porównuje ją z mapą code_refs z repozytorium wiedzy i w przypadku dopasowania wywołuje GitHub API (lub tworzy lokalny znacznik), aby ustawić needs_review: true w odpowiednim dokumencie canonical.
- **Working Memory (STATE.md):**
  - Plik STATE.md posiada stałą strukturę sekcji (## Aktualny Cel, ## W trakcie - Daniel, ## W trakcie - Wspólnik, ## Blokery i Decyzje).
  - Narzędzie handoff odczytuje lokalne commity z obu repozytoriów (git log --since="24 hours ago") i aktualizuje wyłącznie sekcję właściwego autora, minimalizując ryzyko konfliktów przy mergowaniu.
- **Telemetry Exporter:**
  - Samodzielny skrypt w Pythonie uruchamiany cyklicznie (np. codziennie o 06:00), generujący statyczny plik Markdown w metrics/ i aktualizujący lokalny/zdalny indeks.

## 6. Kryteria akceptacji v0.4

- **Test Spec-to-Code:** Wywołanie prepare_dev_context dla wybranej funkcji Naniby.app generuje kompletny brief zawierający wymagania z kanon/, powiązane pliki z repozytorium kodu oraz ewentualne ostrzeżenia historyczne w czasie poniżej 5 sekund.
- **Test Code-to-Docs Drift:** Modyfikacja pliku w repozytorium kodu wskazanego w code_refs automatycznie oznacza powiązany dokument w kanon/ flagą needs_review: true.
- **Test Handoff:** Uruchomienie handoff po serii commitów w kodzie i dokumentacji poprawnie aktualizuje STATE.md, a wywołanie get_current_focus na drugim komputerze zwraca aktualny stan prac.
- **Test Prywatności Metryk:** Próba wrzucenia do metrics/ pliku zawierającego wzorzec adresu e-mail lub klucza API zostaje zablokowana przez automatyczną walidację (NFR-03c).
- **Test Audytu:** Wywołanie promptu audit_architecture_and_cost dla nowej propozycji funkcji poprawnie weryfikuje ją względem limitu 0 PLN i obecnych ustaleń architektonicznych.

## 7. Ryzyka specyficzne dla v0.4 i mitygacja

| Ryzyko | Prawdop. | Wpływ | Mitygacja |
|---|---|---|---|
| Konflikty edycji w pliku STATE.md – obaj założyciele uruchamiają handoff równolegle. | Średnie | Niski | Podział pliku STATE.md na wyraźnie odseparowane sekcje per autor oraz użycie git pull --rebase w logice narzędzia handoff. |
| Nieaktualne mapowania code_refs – po refaktoryzacji kodu ścieżki w YAML przestają istnieć. | Wysokie | Średni | Rozszerzenie skryptu doctor (z v0.3) o sprawdzanie, czy wszystkie ścieżki zadeklarowane w code_refs fizycznie istnieją w CODE_REPO_PATH. |
| Przeładowanie kontekstu w prepare_dev_context – zbyt długi brief obniża jakość generowanego kodu przez LLM. | Średnie | Średni | Sztywny budżet tokenów (≤ 4000 tokenów) na wyjściu narzędzia; priorytetyzacja konkretnych sekcji specyfikacji zamiast wklejania całych plików. |
| Wyciek danych osobowych w metrics/ lub feedback/. | Niskie | Wysoki | Agregacja wyłącznie po stronie skryptu eksportującego (brak surowych rekordów) + twardy regex-linter PII w CI blokujący push. |

## 8. Plan wdrożenia v0.4 (Po zamknięciu etapów z v0.3)

Wdrożenie realizowane przyrostowo w 3 krótkich sprintach (szacunkowo 1–2 tygodnie pracy w niepełnym wymiarze):

- **Etap 4.1: Pamięć robocza i Handoff (2 dni)**
  - Utworzenie szablonu STATE.md w repozytorium wiedzy.
  - Implementacja narzędzi handoff oraz get_current_focus w serwerze MCP.
- **Etap 4.2: Most Specyfikacja ↔ Kod (3–4 dni)**
  - Dodanie pola code_refs do schematu YAML oraz walidacji ścieżek w skrypcie doctor.
  - Implementacja narzędzia prepare_dev_context łączącego indeks wiedzy z lokalnym repozytorium kodu.
  - Konfiguracja wykrywania dryfu kodu (Code-to-Docs Drift) przy zmianach w kluczowych katalogach aplikacji.
- **Etap 4.3: Persony audytorskie i telemetria produkcyjna (2–3 dni)**
  - Dodanie MCP Prompts (audit_architecture_and_cost, audit_security_and_privacy, challenge_product_hypothesis).
  - Wpięcie kolekcji metrics/ wraz ze skryptem anonimizującym i walidacją PII (uruchamiane równolegle ze startem produkcyjnym Naniby.app).
