"""Indeks dokumentacji technicznej repozytorium kodu (kolekcja „kod”, FR-02.3, v0.4 CODE_REPO_PATH).

Konfiguracja wersjonowana: .qmd/kod.yml (ścieżki względem repo kodu). Na jej podstawie
zapisujemy prywatny config qmd `naniby-kod.yml` z bezwzględnymi ścieżkami tego komputera.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from .config import Paths

CODE_INDEX = "naniby-kod"
CODE = "kod"


def qmd_config_dir() -> Path:
    if os.environ.get("QMD_CONFIG_DIR"):
        return Path(os.environ["QMD_CONFIG_DIR"])
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "qmd"


def spec(paths: Paths) -> dict[str, dict[str, str]]:
    f = paths.docs / ".qmd" / "kod.yml"
    if not f.is_file():
        return {}
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    return {name: {"path": str(c["path"]), "pattern": str(c.get("pattern") or "**/*.md")} for name, c in (data.get("collections") or {}).items()}


def write_config(paths: Paths) -> Path | None:
    """Zapisuje ~/.config/qmd/naniby-kod.yml; zwraca ścieżkę albo None, gdy brak CODE_REPO_PATH."""
    if paths.code is None:
        return None
    main_cfg = yaml.safe_load(paths.qmd_config.read_text(encoding="utf-8")) or {}
    cfg: dict[str, Any] = {
        "global_context": "Dokumentacja techniczna repozytorium kodu Naniby (ADR, specyfikacje).",
        "models": main_cfg.get("models") or {},
        "collections": {
            name: {"path": str(paths.code / c["path"]), "pattern": c["pattern"]} for name, c in spec(paths).items()
        },
    }
    out = qmd_config_dir() / f"{CODE_INDEX}.yml"
    out.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False)
    if not out.is_file() or out.read_text(encoding="utf-8") != text:
        out.write_text(text, encoding="utf-8")
    return out


def collection_dirs(paths: Paths) -> dict[str, str]:
    """Kolekcja qmd -> katalog względem repo kodu."""
    return {name: c["path"] for name, c in spec(paths).items()}
