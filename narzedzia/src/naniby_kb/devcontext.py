"""prepare_dev_context (BRD v0.4 FR-06.1): Implementation Brief dla agenta kodującego.

Składa w jeden Markdown: wymagania z kanonu, ADR-y/specyfikacje z repo kodu, ostrzeżenia
z archiwum i listę plików kodu do zmiany. Budżet ≤ 4000 tokenów (NFR-02c): z dokumentów
bierzemy najlepiej pasujące sekcje, nie całe pliki.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .conflicts import stems
from .config import KANON, Paths
from .drift import code_refs
from .frontmatter import from_text
from .history import check_historical_context
from .qmd import QmdBackend

MAX_TOKENS = 4000
CHARS_PER_TOKEN = 3.5  # ostrożnie dla polskiego tekstu
MAX_CHARS = int(MAX_TOKENS * CHARS_PER_TOKEN)
SECTION_CHARS = 1400
CODE_PATH = re.compile(r"\b((?:apps|packages|deploy|scripts)/[\w.@/-]+\.[a-zA-Z]{1,5})\b")


def best_sections(body: str, query: str, k: int = 2, limit: int = SECTION_CHARS) -> str:
    body = re.sub(r"(?m)^# .*\n?", "", body)  # tytuł H1 jest już w nagłówku briefu
    parts = re.split(r"(?m)^(?=##+ )", body.strip())
    q = set(stems(query))
    scored = sorted(((len(q & set(stems(p))), i, p) for i, p in enumerate(parts) if p.strip()), key=lambda x: (-x[0], x[1]))
    chosen = sorted(scored[:k], key=lambda x: x[1])  # w kolejności z dokumentu
    out = []
    for _, _, p in chosen:
        p = p.strip()
        out.append(p if len(p) <= limit else p[:limit].rsplit(" ", 1)[0] + " …")
    return "\n\n".join(out)


def _read(base: Path, rel: str) -> str:
    try:
        return (base / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def recommended_files(paths: Paths, canon_hits: list[dict[str, Any]], code_hits: list[dict[str, Any]]) -> list[dict[str, str]]:
    files: dict[str, str] = {}
    for h in canon_hits:
        doc = from_text(h["path"], _read(paths.docs, h["path"]))
        for r in code_refs(doc):
            files.setdefault(r, f"code_refs w {doc.id}")
    if paths.code is not None:
        for h in code_hits:
            for m in CODE_PATH.finditer(_read(paths.code, h["path"])):
                files.setdefault(m.group(1), f"wspomniany w {h['path']}")
    out = []
    for f, why in files.items():
        exists = paths.code is not None and (paths.code / f).exists()
        out.append({"path": f, "why": why, "exists": "tak" if exists else ("nie" if paths.code else "?")})
    return out[:15]


async def prepare_dev_context(paths: Paths, kb: QmdBackend, code: QmdBackend | None, topic: str, keywords: str | None) -> dict[str, Any]:
    canon = _relevant(await kb.query(topic, keywords=keywords, collections=[KANON], limit=4))
    code_hits = _relevant(await code.query(topic, keywords=keywords, collections=list(code.dirs), limit=4)) if code else []
    history = _relevant((await check_historical_context(kb, topic, keywords, 3))["results"])
    files = recommended_files(paths, canon, code_hits)

    parts = [f"# Implementation Brief: {topic}", "",
             "Źródła: kanon repo wiedzy (obowiązujące), dokumentacja repo kodu, archiwum (tylko ostrzeżenia). "
             "Dokumenty z needs_review: true mogą być nieaktualne."]
    parts += ["", "## 1. Wymagania (kanon)"]
    if not canon:
        parts.append("Brak dokumentów w kanonie dla tego tematu: ustal wymagania z założycielem przed kodowaniem.")
    for h in canon:
        flag = " ⚠️ needs_review" if h.get("needs_review") else ""
        parts += ["", f"### {h.get('title')} (`{h['path']}`, updated {h.get('updated')}){flag}",
                  best_sections(from_text(h["path"], _read(paths.docs, h["path"])).body, f"{topic} {keywords or ''}")]
    parts += ["", "## 2. Kontekst techniczny (repo kodu)"]
    if code is None:
        parts.append("Repo kodu nie jest skonfigurowane (CODE_REPO_PATH): brak ADR-ów i specyfikacji technicznych w briefie.")
    elif not code_hits:
        parts.append("Brak trafień w dokumentacji repo kodu.")
    for h in code_hits:
        parts += ["", f"### `{h['path']}` ({h.get('title') or ''})", best_sections(_read(paths.code, h["path"]), f"{topic} {keywords or ''}", k=1)] if paths.code else []
    parts += ["", "## 3. Ostrzeżenia historyczne (archiwum)"]
    if not history:
        parts.append("Brak podobnych odrzuconych pomysłów.")
    for h in history:
        parts.append(f"- **{h.get('title')}** (`{h['path']}`): {str(h.get('why_historical')).rstrip('.')}. {h.get('snippet', '')[:300]}")
    parts += ["", "## 4. Pliki kodu do przejrzenia / modyfikacji"]
    if not files:
        parts.append("Brak wskazań (dodaj `code_refs` do dokumentów kanonu, żeby brief je podawał).")
    for f in files:
        parts.append(f"- `{f['path']}` ({f['why']}; istnieje: {f['exists']})")
    parts += ["", "## 5. Zanim zaczniesz", "- Sprawdź ADR-y repo kodu dla dotkniętych modułów (AGENTS.md w yoomi).",
              "- Jeśli implementacja zmienia ustalenia z kanonu, zaproponuj aktualizację przez `propose_note`."]
    brief = _fit("\n".join(parts))
    return {"topic": topic, "brief": brief, "approx_tokens": int(len(brief) / CHARS_PER_TOKEN),
            "sources": {"kanon": [h["path"] for h in canon], "kod": [h["path"] for h in code_hits], "archiwum": [h["path"] for h in history]},
            "files": files}


def _relevant(hits: list[dict[str, Any]], ratio: float = 0.3) -> list[dict[str, Any]]:
    """Odcina ogon słabych trafień (wynik qmd po fuzji RRF), żeby brief nie puchł od szumu."""
    if not hits:
        return hits
    top = max(h["score"] for h in hits)
    return [h for h in hits if h["score"] >= top * ratio]


def _fit(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS].rsplit("\n", 1)[0] + "\n\n_(brief przycięty do budżetu ~4000 tokenów; pełne dokumenty: get_document)_"
