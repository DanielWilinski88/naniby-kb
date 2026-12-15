"""Ścieżki i stałe wspólne dla serwera MCP, doctor i skryptów CI.

Repo wiedzy: DOCS_REPO_PATH (domyślnie katalog nad `narzedzia/`).
Repo kodu: CODE_REPO_PATH (opcjonalne, np. lokalny klon yoomi) — BRD v0.4, sekcja 5.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Katalogi repo wiedzy = kolekcje qmd (patrz .qmd/index.yml).
KANON = "kanon"
ROBOCZE = "robocze"
ARCHIWUM = "archiwum"
STAN = "stan"  # kolekcja qmd z jednym plikiem STATE.md w katalogu głównym (BRD v0.4 FR-07.1)
STATE_FILE = "STATE.md"
TEAM_FILE = "zespol.yml"
DEFAULT_COLLECTIONS = (STAN, KANON, ROBOCZE)
ALL_COLLECTIONS = (KANON, ROBOCZE, ARCHIWUM)  # katalogi z dokumentami (walidacja, kaskada)
METRICS = "metrics"  # BRD v0.4 FR-08.1, tylko do odczytu
FEEDBACK = "feedback"  # BRD v0.3 FR-02.6 (etap 3.4, po starcie produkcji)
PII_DIRS = (METRICS, FEEDBACK)
SEARCH_COLLECTIONS = (STAN, KANON, ROBOCZE, ARCHIWUM, METRICS)

MAIN_BRANCH = "main"
REMOTE = "origin"

# Znacznik „ten commit jest w indeksie” (lokalny, poza Git, obok indeksu qmd).
INDEX_STAMP = Path(".qmd") / "naniby-indexed.json"


@dataclass(frozen=True)
class Paths:
    docs: Path
    code: Path | None

    @property
    def qmd_config(self) -> Path:
        return self.docs / ".qmd" / "index.yml"

    @property
    def qmd_index(self) -> Path:
        return self.docs / ".qmd" / "index.sqlite"

    @property
    def stamp(self) -> Path:
        return self.docs / INDEX_STAMP


def _default_docs_repo() -> Path:
    # narzedzia/src/naniby_kb/config.py -> repo root
    return Path(__file__).resolve().parents[3]


def load_paths() -> Paths:
    docs = Path(os.environ.get("DOCS_REPO_PATH") or _default_docs_repo()).expanduser().resolve()
    code_env = os.environ.get("CODE_REPO_PATH")
    code = Path(code_env).expanduser().resolve() if code_env else None
    return Paths(docs=docs, code=code)


def qmd_env(cwd: Path) -> dict[str, str]:
    """Środowisko procesów qmd.

    WHY: model embeddingów (Qwen3) jest wpisany w wersjonowanym `.qmd/index.yml`.
    qmd bez terminala pomija niestandardowe modele z configu w repo, dopóki ktoś nie
    wpisze `qmd trust`. Config jest nasz i zmienia się tylko przez PR, więc ufamy mu
    jawnie, zamiast wymagać od wspólnika komendy w terminalu (NFR-08).
    """
    env = dict(os.environ)
    env["QMD_TRUST_LOCAL_CONFIG"] = "1"
    # WHY: qmd rozwiązuje ścieżki kolekcji (./kanon) względem $PWD, nie faktycznego cwd.
    # Proces uruchomiony z innego katalogu (klient MCP, CI) widziałby wtedy 0 plików.
    env["PWD"] = str(cwd)
    return env
