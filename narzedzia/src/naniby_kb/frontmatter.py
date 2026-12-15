"""Odczyt nagłówka YAML (front matter) dokumentów bazy wiedzy."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DELIM = "---"


class FrontMatterError(ValueError):
    pass


@dataclass
class Document:
    path: str  # ścieżka względem repo, z ukośnikami /
    meta: dict[str, Any]
    body: str
    errors: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return str(self.meta.get("id") or Path(self.path).stem)

    @property
    def status(self) -> str:
        return str(self.meta.get("status") or "")


def split(text: str) -> tuple[str | None, str]:
    """Zwraca (surowy YAML albo None, treść)."""
    if text.startswith("﻿"):
        text = text[1:]
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != DELIM:
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == DELIM:
            return "".join(lines[1:i]), "".join(lines[i + 1 :])
    raise FrontMatterError("nagłówek YAML nie jest zamknięty linią ---")


def parse(text: str) -> tuple[dict[str, Any], str]:
    raw, body = split(text)
    if raw is None:
        return {}, body
    try:
        meta = yaml.safe_load(raw) or {}
    except yaml.YAMLError as exc:
        raise FrontMatterError(f"błędny YAML: {exc}") from exc
    if not isinstance(meta, dict):
        raise FrontMatterError("nagłówek YAML musi być mapą klucz: wartość")
    return meta, body


def load(repo: Path, rel: str) -> Document:
    text = (repo / rel).read_text(encoding="utf-8")
    return from_text(rel, text)


def from_text(rel: str, text: str) -> Document:
    try:
        meta, body = parse(text)
        return Document(rel, meta, body)
    except FrontMatterError as exc:
        return Document(rel, {}, text, [str(exc)])


def iter_documents(repo: Path, dirs: tuple[str, ...]) -> Iterator[Document]:
    for d in dirs:
        base = repo / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            if p.name == "README.md":
                continue
            yield load(repo, p.relative_to(repo).as_posix())


def summary(doc: Document) -> dict[str, Any]:
    """Krótki opis dokumentu do odpowiedzi narzędzi MCP."""
    m = doc.meta
    out: dict[str, Any] = {
        "path": doc.path,
        "id": doc.id,
        "title": m.get("title") or doc.id,
        "status": doc.status or None,
        "updated": str(m.get("updated") or "") or None,
    }
    for key in ("summary", "superseded_by", "reason", "needs_review"):
        if m.get(key) not in (None, "", []):
            out[key] = m[key]
    return out


def set_field(text: str, key: str, value: str) -> str:
    """Ustawia pole najwyższego poziomu w nagłówku tekstowo (bez przepisywania całego YAML).

    value to gotowy literał YAML, np. "true". Zachowuje komentarze i kolejność pól.
    """
    import re

    raw, body = split(text)
    if raw is None:
        raise FrontMatterError("brak nagłówka YAML")
    lines = raw.splitlines()
    pat = re.compile(rf"^{re.escape(key)}\s*:")
    for i, ln in enumerate(lines):
        if pat.match(ln):
            lines[i] = f"{key}: {value}"
            break
    else:
        at = next((i for i, ln in enumerate(lines) if re.match(r"^qmd\s*:", ln)), len(lines))
        lines.insert(at, f"{key}: {value}")
    return "---\n" + "\n".join(lines) + "\n---\n" + body
