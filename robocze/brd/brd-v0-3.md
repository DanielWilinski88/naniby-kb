---
id: "brd-v0-3"
title: "BRD v0.3: Centralna Baza Wiedzy i System Operacyjny AI dla Naniby.app"
created: "2026-12-14"
updated: "2026-12-14"
author: "Daniel"
category: spec
summary: "Wymagania biznesowe v0.3: zapis przez AI (propose_note, log_decision), higiena w CI (depends_on, needs_review, linter sprzeczności), whats_new, check_historical_context, Obsidian i doctor."
status: draft
superseded_by: ""
qmd:
  metadata:
    status: draft
    category: spec
---

# BRD v0.3: Centralna Baza Wiedzy i System Operacyjny AI dla Naniby.app

- **Data:** 2026-12-14
- **Autorzy:** Daniel & Co-founder (Naniby.app)
- **Status:** Draft do analizy (ewolucja po wdrożeniu v0.2)
- **Budżet:** 0 PLN nowych kosztów infrastrukturalnych

> Stan wdrożenia w tym repo: [`narzedzia/README.md`](../../narzedzia/README.md).

## Podsumowanie zmian względem wersji 0.2

Wersja 0.2 skupiała się na bezpiecznej migracji rozproszonych dokumentów (~2000 plików), kuracji kanonu oraz uruchomieniu lokalnego wyszukiwania przez MCP. Wersja 0.3 przekształca pasywną bazę wiedzy w aktywny system współpracy (Startup OS): zamyka pętlę zapisu (write-back z poziomu AI), automatyzuje wykrywanie sprzeczności i efektu domina przy zmianie ustaleń, usprawnia asynchroniczną komunikację między założycielami oraz obniża próg wejścia na Windowsie.

Najważniejsze ewolucje względem v0.2:

| Obszar | Stan w v0.2 | Zmiana w v0.3 |
|---|---|---|
| Zapis i tworzenie wiedzy (FR-04) | Tylko odczyt w MVP; propose_note jako pojedyncza funkcja w Fazie 2. | Wprowadzenie ustrukturyzowanych workflowów zapisu (MCP Prompts): automatyczny Decision Logger po sesji z AI oraz Cross-Repo Impact Analysis łączący zmiany biznesowe z kodem. |
| Higiena i spójność (FR-05) | Ręczne przeglądy kwartalne i prosta walidacja składni YAML. | Zautomatyzowana higiena w CI (GitHub Actions): semantyczny linter sprzeczności przy Pull Requestach oraz propagacja flagi needs_review po grafie zależności (depends_on). |
| Synchronizacja założycieli | Wymiana zmian przez surowy git pull i ręczne sprawdzanie historii. | Narzędzie MCP whats_new(since_date) generujące briefing ze zmian wprowadzonych przez drugiego założyciela. |
| Wykorzystanie archiwum | Archiwum (archiwum/ i superseded) odcięte od domyślnego wyszukiwania. | Dedykowane narzędzie check_historical_context (tryb Devil's Advocate), pozwalające celowo weryfikować nowe pomysły na tle wcześniej odrzuconych koncepcji. |
| UX na Windowsie i diagnostyka | Wspólnik używa GitHub Desktop; brak narzędzi diagnostycznych środowiska. | Rekomendacja Obsidiana jako darmowej nakładki wizualnej na repozytorium (szablony, graf linków) oraz skrypt diagnostyczny doctor (health check) dla obu systemów. |
| Sygnały zewnętrzne (Faza 3) | Brak w zakresie. | Przygotowanie architektury kolekcji read-only pod przyszłe dane z produkcji (feedback użytkowników, monitoring konkurencji). |

## 1. Cel biznesowy i kontekst

Po wdrożeniu fundamentu z v0.2 (repozytorium Markdown + lokalny indeks hybrydowy + serwer MCP) zespół Naniby.app posiada spójne źródło prawdy. Celem wersji 0.3 jest wyeliminowanie tarcia w codziennej pracy nad rozwojem produktu:

- Wiedza ma powstawać jako produkt uboczny rozmów z AI, bez ręcznego przepisywania ustaleń.
- Zmiana w jednym dokumencie ma automatycznie sygnalizować potencjalne sprzeczności i nieaktualności w pozostałych.
- Obaj założyciele (pracujący na macOS i Windows) muszą mieć błyskawiczny wgląd w postępy drugiej strony oraz niezawodne środowisko lokalne.

Mierniki sukcesu v0.3:

- Minimum 70% nowych ustaleń produktowych trafia do repozytorium za pośrednictwem workflowów AI (PR z szablonem), a nie przez ręczne tworzenie plików od zera.
- 100% zmian w dokumentach canonical przechodzi automatyczną weryfikację spójności przed scaleniem.
- Czas porannego nadrobienia zmian wprowadzonych przez wspólnika (briefing whats_new) wynosi poniżej 2 minut.
- Diagnostyka problemu ze środowiskiem MCP na dowolnym laptopie zajmuje poniżej 1 minuty (skrypt doctor).
- Dodatkowy koszt miesięczny: 0 PLN.

## 2. Zakres projektu (Scope)

W zakresie (v0.3 – Faza 2 i Faza 3 rozwoju):

- **Aktywny zapis (Write-back & MCP Prompts):** Tworzenie notatek decyzyjnych i propozycji zmian przez AI na osobnych gałęziach Git z otwarciem Pull Requesta.
- **Automatyzacja spójności (CI Gate):** GitHub Actions wykrywające sprzeczności semantyczne oraz obsługujące zależności między dokumentami (depends_on).
- **Narzędzia współpracy:** Briefing zmian (whats_new) oraz audyt historyczny (check_historical_context).
- **Wsparcie UX i operacyjne (DX):** Konfiguracja Obsidiana (szablony, wtyczka Git) jako opcjonalnego UI dla wspólnika na Windowsie oraz wieloplatformowy skrypt diagnostyczny doctor.
- **Rozszerzalność kolekcji:** Wsparcie dla zewnętrznych źródeł read-only (feedback/, competitors/).

Poza zakresem:

- Automatyczne mergowanie zmian generowanych przez AI do gałęzi main bez akceptacji człowieka.
- Własna aplikacja webowa (zastępowana przez lokalny edytor Markdown / Obsidian i klientów LLM).
- Płatne modele chmurowe do indeksowania lub płatne bazy wektorowe.

## 3. Wymagania funkcjonalne (FR)

Priorytety dla etapu v0.3: M (Must – kluczowe dla usprawnienia pracy), S (Should – wysoka wartość dodana), C (Could – po starcie publicznym aplikacji).

### FR-01 & FR-02: Ewolucja schematu danych i repozytorium

| ID | Wymaganie | Priorytet |
|---|---|---|
| FR-02.4 | Rozszerzenie schematu YAML o graf zależności: Dodanie opcjonalnych pól depends_on: [lista-id] oraz needs_review: boolean w nagłówkach dokumentów canonical. | M |
| FR-02.5 | Integracja z Obsidianem (Windows/macOS): Konfiguracja katalogu .obsidian (lub współdzielonych szablonów w .templates/) umożliwiająca wspólnikowi wygodną edycję, podgląd grafu powiązań ([[linki]]) i tworzenie dokumentów jednym kliknięciem bez znajomości składni YAML. | M |
| FR-02.6 | Kolekcje sygnałów zewnętrznych (Read-Only): Obsługa osobnych kolekcji feedback/ (zanonimizowane zgłoszenia użytkowników) oraz competitors/ (analizy rynkowe), odświeżanych skryptami wsadowymi i wykluczonych z domyślnego wyszukiwania kanonu. | C |

### FR-04: Rozbudowa Serwera MCP (Narzędzia i Prompty)

| ID | Narzędzie / Prompt | Zachowanie | Priorytet |
|---|---|---|---|
| FR-04.4 | propose_note (narzędzie) | Zapisuje nowy dokument lub proponowaną edycję istniejącego pliku na dedykowanej gałęzi Git (ai/proposal-<temat>-<data>), waliduje nagłówek YAML i przygotowuje opis zmian do PR. | M |
| FR-04.5 | whats_new (narzędzie) | Przyjmuje parametr since_date (lub last_days). Analizuje historię commitów oraz daty updated i zwraca ustrukturyzowane podsumowanie zmian wprowadzonych przez drugiego założyciela wraz ze ścieżkami plików. | M |
| FR-04.6 | check_historical_context (narzędzie) | Przeszukuje wyłącznie zbiory archiwum/ i dokumenty ze statusem superseded. Służy do weryfikacji, czy dany pomysł był już w przeszłości rozważany lub odrzucony (tryb Devil's Advocate). | S |
| FR-04.7 | log_decision (MCP Prompt) | Gotowy szablon polecenia dla klienta AI: analizuje bieżącą rozmowę, sprawdza w kanon/ ewentualne konflikty, formatuje ustalenia w standardzie ADR/Decyzji i wywołuje propose_note. | M |
| FR-04.8 | check_code_impact (MCP Prompt) | Porównuje proponowaną zmianę w specyfikacji biznesowej (kanon/) z kolekcją dokumentacji technicznej z repozytorium kodu (FR-02.3) i listuje moduły wymagające aktualizacji. | S |

### FR-05: Zautomatyzowana higiena wiedzy (CI / GitHub Actions)

| ID | Wymaganie | Priorytet |
|---|---|---|
| FR-05.4 | Propagacja efektu domina (depends_on): Gdy dokument A zmienia status na superseded lub przechodzi istotną modyfikację w kanon/, automatyczny skrypt (hook lub GitHub Action) ustawia needs_review: true we wszystkich dokumentach posiadających ID dokumentu A w polu depends_on. | M |
| FR-05.5 | Semantyczny Linter Sprzeczności (PR Gate): Przy otwarciu Pull Requesta do kanon/, workflow CI porównuje zmieniany dokument z top-5 najbardziej podobnymi dokumentami kanonicznymi i publikuje komentarz z listą potencjalnych rozbieżności (np. sprzeczne limity, ceny, założenia UX). | S |
| FR-05.6 | Skrypt diagnostyczny doctor: Wieloplatformowy skrypt (doctor.sh / doctor.ps1 lub komenda CLI) weryfikujący stan lokalnego środowiska: aktualność repozytorium względem origin/main, spójność hasha indeksu z aktualnym commitem, obecność modeli GGUF oraz status procesu MCP. | M |

## 4. Wymagania niefunkcjonalne (NFR)

Zachowane zostają wszystkie wymagania z wersji 0.2 (NFR-01 do NFR-06), z następującymi uzupełnieniami dla nowych funkcji:

| ID | Wymaganie | Próg i pomiar |
|---|---|---|
| NFR-01b Koszty CI i analizy | Semantyczny linter w GitHub Actions (FR-05.5) musi mieścić się w darmowych limitach minut GitHub Actions (2000 min/mies. dla repo prywatnych) oraz wykorzystywać darmowe limity API lub lekkie porównanie lokalne przed pushowaniem. | 0 PLN dodatkowych opłat miesięcznych. |
| NFR-02b Wydajność nowych narzędzi | Czas wykonania whats_new oraz check_historical_context nie może degradować responsywności klienta AI. | p95 ≤ 4 s (w tym operacje git log i przeszukanie archiwum). |
| NFR-07 Bezpieczeństwo zapisu (Human-in-the-Loop) | Żadne narzędzie MCP nie może wykonywać bezpośredniego git push do gałęzi main ani nadpisywać plików w kanon/ bez jawnego zatwierdzenia Pull Requesta przez człowieka. | 100% zmian z AI izolowanych na gałęziach roboczych ai/*. |
| NFR-08 Ergonomia (Zero-CLI dla wspólnika) | Wszystkie nowe funkcje (tworzenie notatek z szablonów, uruchamianie diagnostyki doctor, przeglądanie zmian) muszą być dostępne z poziomu GUI (Obsidian / GitHub Desktop / skrót na pulpicie) na systemie Windows. | Brak konieczności wpisywania komend Git lub Python przez wspólnika. |

## 5. Architektura rozszerzeń v0.3

Architektura bazuje na stosie z v0.2 (qmd / LanceDB + GitHub + lokalne modele GGUF) i dokłada warstwę automatyzacji Git oraz cienką warstwę logiki biznesowej MCP:

- **Warstwa MCP Wrapper (Thin Python/TS Layer):**
  - Ponieważ wbudowany serwer MCP w qmd obsługuje głównie operacje odczytu (query, get), w wersji 0.3 włączamy cienki serwer MCP (np. FastMCP w Pythonie), który deleguje wyszukiwanie wektorowe do silnika qmd/LanceDB, a sam realizuje logikę operacji Git (propose_note, whats_new), filtrowanie archiwum (check_historical_context) oraz szablony promptów (log_decision, check_code_impact).
- **Warstwa CI/CD (GitHub Actions):**
  - validate-yaml.yml – blokuje merge przy błędnych metadanych lub braku wymaganych pól.
  - dependency-cascade.yml – skrypt w Pythonie parsujący frontmatter YAML wszystkich plików i aktualizujący flagi needs_review przy zmianie dokumentów nadrzędnych.
  - conflict-check.yml – uruchamia lekki skrypt sprawdzający podobieństwo kosinusowe zmienianego pliku względem reszty kanonu i prosi LLM (np. darmowy tier Gemini Flash API lub lokalny pre-push hook) o wskazanie ewentualnych sprzeczności merytorycznych w komentarzu do PR.
- **Warstwa UI/DX (Obsidian + Skrypt doctor):**
  - Folder repozytorium otwierany jako Vault w darmowym Obsidianie (wtyczki: Git, Templater, Front Matter Title).
  - Skrypt doctor.py zapakowany jako klikalny plik .command (macOS) i .bat (Windows), generujący czytelny raport [OK] / [WARN] / [ERR] w terminalu.

## 6. Kryteria akceptacji v0.3

- **End-to-End Decision Flow:** Podczas sesji w Claude Code lub Cursor model wywołuje prompt log_decision, tworzy poprawnie sformatowany plik na gałęzi ai/*, a po zmergowaniu PR przez człowieka plik automatycznie pojawia się w lokalnym indeksie obu założycieli.
- **Test efektu domina:** Zmiana statusu dokumentu bazowego (np. architektura-auth) na superseded automatycznie oznacza wszystkie powiązane z nim dokumenty flagą needs_review: true.
- **Test pamięci historycznej:** Zapytanie AI przez check_historical_context o koncepcję odrzuconą w trakcie migracji v0.2 poprawnie zwraca stary dokument wraz z powodem odrzucenia.
- **Test synchronizacji:** Narzędzie whats_new uruchomione na laptopie wspólnika poprawnie raportuje commity dodane przez Daniela w ciągu ostatnich 7 dni.
- **Test ergonomii Windows:** Wspólnik jest w stanie utworzyć nowy dokument ze szablonu w Obsidianie, zsynchronizować go przez GUI oraz uruchomić skrypt doctor.bat jednym kliknięciem.

## 7. Ryzyka specyficzne dla v0.3 i mitygacja

| Ryzyko | Prawdop. | Wpływ | Mitygacja |
|---|---|---|---|
| Zaśmiecanie repozytorium przez AI (propose_note) – modele generują zbyt rozwlekłe lub zbędne notatki po każdej rozmowie. | Średnie | Średni | Izolacja na gałęziach ai/* oraz wymóg ręcznego zatwierdzenia PR (NFR-07). Szablony promptów wymuszają zwięzłą strukturę (max 1 strona A4). |
| Fałszywe alarmy lintera sprzeczności – bot w PR zgłasza konflikty tam, gdzie ich nie ma, powodując "ślepotę na alerty". | Średnie | Niski | Wysoki próg podobieństwa (tylko dokumenty z tego samego obszaru/kategorii) oraz traktowanie komentarza bota wyłącznie jako podpowiedzi informacyjnej (non-blocking check). |
| Konflikty plików konfiguracyjnych Obsidiana (.obsidian/workspace.json) w Git między macOS a Windows. | Wysokie | Niski | Dodanie plików stanu okna Obsidiana (workspace*.json) do .gitignore, przy jednoczesnym wersjonowaniu wyłącznie szablonów i ustawień wtyczek. |
| Wyciek danych przez zewnętrzne API w GitHub Actions (przy sprawdzaniu sprzeczności w PR). | Niskie | Wysoki | Skrypt CI całkowicie pomija pliki z flagą sensitive: true lub ogranicza sprawdzanie sprzeczności do lokalnego hooka pre-push korzystającego z lokalnej Ollamy. |

## 8. Plan wdrożenia v0.3 (Po zamknięciu Faz 0–4 z v0.2)

Wdrożenie v0.3 jest podzielone na małe, niezależne przyrosty (każdy do zrealizowania w 1–2 wieczory):

- **Etap 3.1: Narzędzia odczytu i diagnostyki (2 dni)**
  - Implementacja skryptu diagnostycznego doctor (Windows + macOS).
  - Dodanie narzędzi whats_new oraz check_historical_context do serwera MCP.
  - Konfiguracja Obsidiana i szablonów na laptopie wspólnika.
- **Etap 3.2: Aktywny zapis przez AI (2 dni)**
  - Implementacja narzędzia propose_note (tworzenie brancha + walidacja YAML).
  - Dodanie MCP Prompts: log_decision oraz check_code_impact.
- **Etap 3.3: Automatyzacja spójności w CI (2–3 dni)**
  - Rozszerzenie schematu YAML o depends_on i needs_review.
  - Uruchomienie GitHub Action propagującego flagi przeglądu oraz semantycznego lintera sprzeczności w Pull Requestach.
- **Etap 3.4: Kolekcje zewnętrzne (Opcjonalnie, po starcie Naniby.app)**
  - Podpięcie skryptów zrzucających feedback użytkowników do kolekcji feedback/.
