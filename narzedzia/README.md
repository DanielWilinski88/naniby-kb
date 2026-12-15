# Narzędzia bazy wiedzy (serwer MCP, doctor, indeks)

Implementacja BRD [v0.3](../robocze/brd/brd-v0-3.md) i [v0.4](../robocze/brd/brd-v0-4.md). Kod w Pythonie (`src/naniby_kb/`), uruchamiany przez [uv](https://docs.astral.sh/uv/), który sam instaluje Pythona i zależności.

## Stan wdrożenia

| Etap | Co | Stan |
|------|----|------|
| 3.1 | `doctor`, `whats_new`, `check_historical_context`, Obsidian | ✅ |
| 3.2 | `propose_note`, prompty `log_decision`, `check_code_impact`, kolekcja `kod` | ✅ |
| 3.3 | `depends_on` / `needs_review`, kaskada w CI, linter sprzeczności | ✅ |
| 3.4 | kolekcje zewnętrzne (`feedback/`, `competitors/`) | pominięty do startu produkcji |
| 4.1 | `STATE.md`, `handoff`, `get_current_focus` | ✅ |
| 4.2 | `code_refs`, `prepare_dev_context`, wykrywanie dryfu | ✅ |
| 4.3 | persony audytorskie, `metrics/` z walidacją PII (eksport z bazy po starcie produkcji) | ✅ szkielet |

## Architektura

```
klient AI (Claude Desktop / Claude Code / Cursor)
   │ MCP (stdio)
   ▼
naniby-kb-mcp  (src/naniby_kb/server.py, mcp 2.x MCPServer = dawny FastMCP)
   ├── search / check_historical_context ──► qmd mcp (ciepły proces, rerank=false)
   │                                           └── .qmd/index.sqlite (lokalny, poza Git)
   ├── whats_new ─────────────────────────► git log origin/main (po krótkim fetch)
   └── w tle co 60 s: indeks nieaktualny? → qmd update + qmd embed
```

- **Wyszukiwanie** deleguje do qmd: zapytanie typowane `lex` (BM25) + `vec` (wektory Qwen3-Embedding-0.6B), zawsze bez rerankera (na CPU ok. 60 s na pytanie i bez zysku w pilocie).
- **Konfiguracja qmd** jest wersjonowana w [`.qmd/index.yml`](../.qmd/index.yml): kolekcje `kanon`, `robocze`, `archiwum` (archiwum poza domyślnym wyszukiwaniem) i model embeddingów. Indeks i modele są lokalne.
- **Świeżość indeksu:** znacznik `.qmd/naniby-indexed.json` zapisuje commit i odcisk plików, z których zbudowano indeks. Serwer co minutę sprawdza, czy coś się zmieniło (np. po *Pull origin*), i sam doindeksowuje. Dzięki temu dokument z zmergowanego PR pojawia się w wyszukiwaniu obu założycieli bez ręcznej akcji.
- **Filtr statusu** w qmd działa tylko na bloku `qmd.metadata` w nagłówku; status i kategorię wpisujemy więc dwa razy (szablony robią to same).

## Narzędzia MCP

| Narzędzie | Do czego |
|-----------|----------|
| `search(query, keywords?, collections?, limit?)` | wyszukiwanie w `kanon` + `robocze` (archiwum tylko na żądanie); wynik ma status, tytuł, datę `updated` z nagłówka |
| `get_document(path)` | pełna treść pliku `.md` z repo |
| `whats_new(since_date? \| last_days?, include_mine?)` | commity drugiego założyciela (domyślnie 7 dni) z `origin/main` po `git fetch`, z listą dokumentów, ich statusem i podpowiedzią, czy trzeba zrobić *Pull* |
| `check_historical_context(idea, keywords?, limit?)` | tylko `archiwum/` i dokumenty `superseded`/`archive`; zwraca powód z pola `reason` albo `superseded_by` |
| `prepare_dev_context(feature_topic, keywords?)` | Implementation Brief dla agenta kodującego: najtrafniejsze sekcje z kanonu, ADR-y i specyfikacje repo kodu, ostrzeżenia z archiwum, pliki kodu (`code_refs` i ścieżki z ADR-ów); maks. ok. 4000 tokenów |
| `get_current_focus()` | na start rozmowy: `STATE.md` z GitHuba (po `fetch`, nawet bez *Pull*) i lista dokumentów z `needs_review: true` |
| `handoff(section_text?, hours?)` | bez tekstu: moje commity z 24 h (repo wiedzy i kodu) i obecna sekcja; z tekstem: zapis mojej sekcji „W trakcie - …” w `STATE.md` |
| `propose_note(path, content, topic, description, branch?)` | zapis propozycji na gałęzi `ai/proposal-<temat>-<data>` i push; zwraca link do utworzenia PR oraz tytuł i opis PR |

Prompty MCP (w Claude Desktop: ikona „+” → prompty serwera naniby-kb; w Claude Code: `/mcp__naniby-kb__log_decision`):

| Prompt | Do czego |
|--------|----------|
| `log_decision(topic?)` | po rozmowie: wyciąga decyzje, sprawdza konflikty w kanonie i archiwum, formatuje notatkę (maks. 1 strona) i po akceptacji woła `propose_note` |
| `handoff` | koniec dnia: zbiera commity, pisze sekcję (zrobione / w toku / następne), po akceptacji zapisuje i daje briefing dla wspólnika |
| `audit_architecture_and_cost(proposal?)` | pragmatyczny architekt: koszt przy limicie 0 PLN (darmowe limity, 100 i 10 000 rodzin), wydajność, zgodność z ADR-ami; werdykt |
| `audit_security_and_privacy(spec?)` | recenzent bezpieczeństwa: dane osobowe i RODO, autoryzacja rodzic/dziecko, treści AI dla dzieci, reguły `sensitive` i PII |
| `challenge_product_hypothesis(hypothesis?)` | adwokat diabła: archiwum + kanon + `metrics/` (+ `feedback/`, gdy powstanie) przeciw hipotezie; najtańszy test |
| `check_code_impact(change?)` | szuka w dokumentacji repo kodu (kolekcja `kod`) modułów, API, tabel i ADR-ów do aktualizacji po zmianie specyfikacji |

### propose_note i bezpieczeństwo zapisu (NFR-07)

- Commit powstaje bez dotykania kopii roboczej i bieżącej gałęzi (tymczasowy indeks gita + `commit-tree`), więc otwarte pliki i niezapisane zmiany zostają jak były.
- Gałąź zawsze `ai/...`; narzędzie odmawia innej. Nowe dokumenty tylko w `robocze/` ze statusem `draft`/`unreviewed`. Zmiana dokumentu z `kanon/` jest dozwolona tylko jako propozycja na gałęzi.
- Nagłówek przechodzi walidację (`schema.py`: wymagane pola, statusy zgodne z katalogiem, daty, unikalne `id`, `superseded_by`); blok `qmd.metadata` uzupełnia się sam.
- Gdy push się nie uda (np. brak dostępu gita do GitHuba na Windowsie), gałąź zostaje lokalnie: GitHub Desktop → *Current branch* → gałąź `ai/...` → *Publish branch*.
- Uwaga: na prywatnym repo w darmowym planie GitHuba nie da się włączyć ochrony gałęzi `main`, więc NFR-07 pilnuje narzędzie, a nie GitHub.

### STATE.md i handoff (BRD v0.4, FR-07)

- [`STATE.md`](../STATE.md) w katalogu głównym ma stałe sekcje: `## Aktualny Cel`, `## W trakcie - Daniel`, `## W trakcie - Wspólnik`, `## Blokery i Decyzje`. Jest osobną kolekcją `stan`, przeszukiwaną domyślnie.
- Kto jest kim: [`zespol.yml`](../zespol.yml) (dopasowanie po `git user.name`/`user.email`; osoba bez dopasowania dostaje sekcję z pustą listą).
- `handoff` zmienia wyłącznie sekcję autora i pole `updated`. Zapis to commit samego `STATE.md` prosto na `main` (BRD v0.4 to dopuszcza; to jedyny wyjątek od zasady „AI tylko na gałęziach `ai/*`”). Commit powstaje na świeżym `origin/main` i jest ponawiany, gdy wspólnik wypchnął coś w międzyczasie, co odpowiada `pull --rebase` z tabeli ryzyk. Kopia robocza zostaje nietknięta; lokalny `main` przesuwa się tylko, gdy był aktualny, a `STATE.md` nie ma lokalnych zmian.

### Most specyfikacja ↔ kod (BRD v0.4, FR-06)

- Pole `code_refs: [apps/api/src/billing.ts, …]` w nagłówku dokumentu kanonu: ścieżki względem katalogu głównego yoomi. Walidacja sprawdza format, `doctor` sprawdza, czy pliki istnieją w `CODE_REPO_PATH`.
- **Dryf** (`naniby-kb-drift`): commit w yoomi dotykający ścieżki z `code_refs`, nowszy niż `updated` dokumentu, daje `needs_review: true`. Po przeglądzie ustaw `needs_review: false` i podbij `updated`; alarm nie wróci. Nic nie jest zapisywane poza samymi dokumentami.
- Workflow [`code-drift.yml`](../.github/workflows/code-drift.yml) w tym repo działa codziennie o 5:15 UTC i na żądanie. Czyta yoomi (bez zmian w repo kodu, NFR-09) i commituje flagi na `main`. **Wymaga sekretu `YOOMI_READ_TOKEN`**: GitHub → Settings → Developer settings → Fine-grained tokens, dostęp tylko do `yoomi`, uprawnienie *Contents: Read-only*. Potem w `naniby-kb`: Settings → Secrets and variables → Actions → `YOOMI_READ_TOKEN`. Bez sekretu workflow tylko zostawia notkę.
- Lokalnie: `uv run --project narzedzia naniby-kb-drift --code ~/code/yoomi [--apply]`.

### Metryki z produkcji (BRD v0.4, FR-08) i PII

- [`metrics/`](../metrics/) to kolekcja qmd `metrics`, poza domyślnym wyszukiwaniem (`search` z `collections: ["metrics"]`).
- `naniby-kb-metrics --z-pliku agregaty.json [--data RRRR-MM-DD]` zapisuje `metrics/RRRR-MM-DD-summary.md`. Przyjmuje wyłącznie liczby, ukrywa komórki z mniej niż 5 osobami i przed zapisem skanuje PII; przy trafieniu nic nie zapisuje.
- `naniby-kb-pii` i workflow `pii-check.yml` dają czerwony check, gdy w `metrics/` albo `feedback/` jest e-mail, IP, UUID, numer telefonu, `user_id`, JWT, klucz API lub długi sekret. Raport nie powtarza znalezionej wartości.
- Szkielet: źródłem jest plik JSON z agregatami. Zapytanie do bazy PRD i harmonogram (cron) dodamy po starcie produkcji, bo wymagają decyzji o dostępie do bazy produkcyjnej. `analyze_product_signal` (FR-08.3, priorytet C) czeka na dane.

### Kolekcja `kod` (dokumentacja repo kodu)

Po ustawieniu `CODE_REPO_PATH` (lokalny klon yoomi) serwer indeksuje dokumentację techniczną według [`.qmd/kod.yml`](../.qmd/kod.yml): `.ai/*.md`, `.ai/decisions/` (ADR-y) i wybrane katalogi `docs/` (ok. 1100 plików). To osobny, nazwany indeks qmd (`naniby-kod`, config w `~/.config/qmd/naniby-kod.yml`), bo qmd nie pozwala kolekcjom z wersjonowanej konfiguracji wychodzić poza repo. `search` z `collections: ["kod"]` i `get_document(path, repo="kod")`. Pierwsze indeksowanie na CPU potrwa kilka godzin.

## Higiena w CI (GitHub Actions)

| Workflow | Kiedy | Co robi |
|----------|-------|---------|
| `validate-yaml.yml` | PR i push na `main` w `kanon/`, `robocze/`, `archiwum/` | `naniby-kb-validate`: czerwony check przy błędnym nagłówku (pola, statusy, `depends_on` do nieistniejących id, cykle jako ostrzeżenie) |
| `dependency-cascade.yml` | jw. | efekt domina (FR-05.4): gdy dokument przechodzi na `superseded`/`archive`, opuszcza kanon albo zmienia się jego treść w `kanon/` (sama zmiana nagłówka się nie liczy), wszystkie dokumenty z jego id w `depends_on`, także pośrednio, dostają `needs_review: true`. W PR: commit na gałąź PR i komentarz z łańcuchem przyczyn; przy commicie prosto na `main` (GitHub Desktop): commit na `main` |
| `conflict-check.yml` | PR zmieniający `kanon/` | linter sprzeczności (FR-05.5): top-5 podobnych dokumentów kanonu (TF-IDF, najpierw ta sama kategoria) i zdania o wspólnych słowach z różnymi liczbami (ceny, limity). Komentarz w PR, nigdy nie blokuje |

Po commicie automatu w PR GitHub Desktop pokaże, że gałąź ma nowe zmiany: kliknij *Pull origin*. Flagę `needs_review` zdejmuje człowiek (`false`) po sprawdzeniu dokumentu.

Linter działa w całości na runnerze GitHuba: treść dokumentów nie trafia do zewnętrznego API (np. Gemini). Ocenę modelem językowym można zrobić lokalnie przez Ollamę: `uv run --project narzedzia naniby-kb-conflicts --base origin/main --llm ollama`. Dokumenty z `sensitive: true` są wtedy pomijane. Lokalnie to samo co CI: `naniby-kb-cascade --base origin/main [--apply]`.

Pola nagłówka dodane w 3.3: `depends_on: [id, …]`, `needs_review: true|false`, `sensitive: true|false` (szablony mają je od razu).

## Instalacja

Raz na komputer: [Node.js 22 LTS](https://nodejs.org), [uv](https://docs.astral.sh/uv/getting-started/installation/), na Windowsie też [Git for Windows](https://git-scm.com/download/win) (GitHub Desktop nie udostępnia gita innym programom). Potem dwuklik:

| | Windows | macOS |
|---|---|---|
| instalacja (qmd, wpis w Claude Desktop, pierwszy indeks) | `skroty\instaluj.bat` | `skroty/instaluj.command` |
| diagnostyka | `skroty\doctor.bat` | `skroty/doctor.command` |
| ręczne odświeżenie indeksu | `skroty\indeks.bat` | `skroty/indeks.command` |

Na macOS pierwszy raz: prawy klik na pliku → *Otwórz* (Gatekeeper). Pierwsze indeksowanie na CPU trwa długo (ok. 32 fragmenty/min w pilocie); przerwane wznawia się przy kolejnym uruchomieniu.

Claude Code w tym repo używa [`.mcp.json`](../.mcp.json) (serwer startuje z katalogu repo). Claude Desktop konfiguruje `instaluj` (wpis `naniby-kb` z pełną ścieżką do `uv` i `DOCS_REPO_PATH`; poprzedni plik zostaje jako `.json.bak`).

Ręcznie (terminal):

```bash
npm install -g @tobilu/qmd@2.9.0
uv run --project narzedzia naniby-kb-reindex     # indeks (pierwszy raz długo)
uv run --project narzedzia naniby-kb-doctor      # raport [OK]/[WARN]/[ERR]
uv run --project narzedzia naniby-kb-validate    # walidacja nagłówków YAML wszystkich dokumentów
uv run --project narzedzia naniby-kb-setup --kod ~/code/yoomi   # instalacja z kolekcją kod
uv run --project narzedzia naniby-kb-mcp         # serwer MCP (stdio), zwykle startuje go klient
```

## doctor

Sprawdza: Pythona i uv, gita, gałąź i zgodność z `origin/main` (po `fetch`), Node.js i wersję qmd, czy indeks odpowiada bieżącemu commitowi, modele GGUF i wektory (przez `qmd doctor`), start serwera MCP (initialize + lista narzędzi), czy serwer działa jako proces, wpis w Claude Desktop. Każdy problem ma podpowiedź „co zrobić”. Kod wyjścia 1 przy `[ERR]`. Działa bez zależności (sama biblioteka standardowa), więc pokaże też, że zależności się nie zainstalowały.

## Testy

```bash
cd narzedzia
uv run --group dev pytest -q
# z wyszukiwaniem wektorowym (lokalny plik modelu):
NANIBY_KB_TEST_EMBED_MODEL=/ścieżka/Qwen3-Embedding-0.6B-Q8_0.gguf uv run --group dev pytest -q
```

Testy budują tymczasowe repo z historią dwóch autorów i zdalnym `origin`; testy wyszukiwania uruchamiają prawdziwy qmd z modelem.

## Zmienne środowiskowe

| Zmienna | Domyślnie | Znaczenie |
|---------|-----------|-----------|
| `DOCS_REPO_PATH` | katalog nad `narzedzia/` | repo wiedzy |
| `CODE_REPO_PATH` | brak | lokalny klon repo kodu (yoomi): kolekcja `kod` (instalacja: `naniby-kb-setup --kod <ścieżka>`) |
| `NANIBY_KB_AUTO_REINDEX` | `1` | `0` wyłącza odświeżanie indeksu w tle |
| `QMD_FORCE_CPU` | brak | `1` pomija wykrywanie GPU w qmd |
