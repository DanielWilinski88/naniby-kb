"""Schemat nagłówka YAML dokumentów i walidacja (propose_note, CI validate-yaml).

Zasady z README repo: status zgodny z katalogiem, blok qmd.metadata zgodny z polami
głównymi (qmd filtruje tylko po nim), superseded wymaga superseded_by.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any

from .frontmatter import Document

STATUSES = ("canonical", "draft", "unreviewed", "superseded", "archive")
CATEGORIES = ("decision", "spec", "note", "research", "chat-distillate")
REQUIRED = ("id", "title", "created", "updated", "author", "category", "summary", "status")
DATE_FIELDS = ("created", "updated")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

# katalog najwyższego poziomu -> dozwolone statusy
DIR_STATUSES = {
    "kanon": ("canonical",),
    "robocze": ("draft", "unreviewed"),
    "archiwum": ("superseded", "archive"),
}
MIRRORED = ("status", "category")  # muszą być też w qmd.metadata


@dataclass(frozen=True)
class Issue:
    path: str
    level: str  # "error" | "warning"
    message: str

    def __str__(self) -> str:
        return f"{self.path}: [{self.level}] {self.message}"


def _is_date(v: Any) -> bool:
    if isinstance(v, dt.date):
        return True
    try:
        dt.date.fromisoformat(str(v))
        return True
    except ValueError:
        return False


def _check_required(doc: Document, err) -> None:
    m = doc.meta
    for key in REQUIRED:
        if m.get(key) in (None, ""):
            err(f"brak wymaganego pola `{key}`")
    if m.get("id") and not ID_RE.match(str(m["id"])):
        err(f"`id` może mieć tylko litery, cyfry, kropki, myślniki i podkreślenia: {m['id']!r}")
    for key in DATE_FIELDS:
        if m.get(key) and not _is_date(m[key]):
            err(f"`{key}` musi być datą RRRR-MM-DD, jest {m[key]!r}")


def _check_values(doc: Document, err) -> None:
    m = doc.meta
    status, category = m.get("status"), m.get("category")
    if status and status not in STATUSES:
        err(f"nieznany status {status!r}; dozwolone: {', '.join(STATUSES)}")
    if category and category not in CATEGORIES:
        err(f"nieznana kategoria {category!r}; dozwolone: {', '.join(CATEGORIES)}")
    if status == "superseded" and not m.get("superseded_by"):
        err("status superseded wymaga pola `superseded_by` (id dokumentu, który go zastąpił)")
    top = doc.path.split("/", 1)[0]
    allowed = DIR_STATUSES.get(top)
    if allowed and status and status not in allowed:
        err(f"w katalogu {top}/ status musi być jednym z: {', '.join(allowed)} (jest {status!r})")


def _check_graph_fields(doc: Document, err) -> None:
    m = doc.meta
    deps = m.get("depends_on")
    if deps is not None and deps != "":
        if not isinstance(deps, list) or not all(isinstance(d, str) and d for d in deps):
            err("`depends_on` musi być listą id dokumentów, np. [cennik, architektura-auth]")
        elif doc.meta.get("id") and str(doc.meta["id"]) in deps:
            err("dokument nie może zależeć sam od siebie")
    refs = m.get("code_refs")
    if refs not in (None, "", []):
        if not isinstance(refs, list) or not all(isinstance(r, str) and r for r in refs):
            err("`code_refs` musi być listą ścieżek w repo kodu, np. [apps/api/src/routes/billing.ts]")
        elif any(r.startswith(("/", "\\")) or ".." in r.replace("\\", "/").split("/") for r in refs):
            err("`code_refs`: ścieżki względem katalogu głównego repo kodu, bez / na początku i bez ..")
    for key in ("needs_review", "sensitive"):
        if key in m and m[key] not in (None, "") and not isinstance(m[key], bool):
            err(f"`{key}` musi być true albo false, jest {m[key]!r}")


def _check_qmd_block(doc: Document, err) -> None:
    qmd_meta = ((doc.meta.get("qmd") or {}).get("metadata") or {}) if isinstance(doc.meta.get("qmd"), dict) else {}
    for key in MIRRORED:
        if doc.meta.get(key) and qmd_meta.get(key) != doc.meta.get(key):
            err(f"qmd.metadata.{key} ({qmd_meta.get(key)!r}) musi być równe `{key}` ({doc.meta.get(key)!r}); wyszukiwarka filtruje tylko po qmd.metadata")


def validate_document(doc: Document) -> list[Issue]:
    issues: list[Issue] = [Issue(doc.path, "error", e) for e in doc.errors]
    if doc.errors:
        return issues
    if not doc.meta:
        return [Issue(doc.path, "error", "brak nagłówka YAML (front matter między liniami ---)")]

    def err(msg: str) -> None:
        issues.append(Issue(doc.path, "error", msg))

    _check_required(doc, err)
    _check_values(doc, err)
    _check_graph_fields(doc, err)
    _check_qmd_block(doc, err)
    stem = doc.path.rsplit("/", 1)[-1].removesuffix(".md")
    if doc.meta.get("id") and str(doc.meta["id"]) != stem:
        issues.append(Issue(doc.path, "warning", f"`id` ({doc.meta['id']}) różni się od nazwy pliku ({stem}); linki [[...]] w Obsidianie działają po nazwie pliku"))
    return issues


def validate_repo(docs: list[Document]) -> list[Issue]:
    """Walidacja całego zbioru: pojedyncze dokumenty + unikalność id + odwołania."""
    issues: list[Issue] = []
    seen: dict[str, str] = {}
    for d in docs:
        issues += validate_document(d)
        if d.meta.get("id"):
            if d.id in seen:
                issues.append(Issue(d.path, "error", f"`id` {d.id!r} jest już użyte w {seen[d.id]}"))
            else:
                seen[d.id] = d.path
    for d in docs:
        ref = d.meta.get("superseded_by")
        if ref and str(ref) not in seen:
            issues.append(Issue(d.path, "warning", f"superseded_by wskazuje nieistniejący dokument {ref!r}"))
        deps = d.meta.get("depends_on")
        if isinstance(deps, list):
            for dep in deps:
                if isinstance(dep, str) and dep not in seen:
                    issues.append(Issue(d.path, "error", f"depends_on wskazuje nieistniejący dokument {dep!r}"))
    for cycle in find_cycles(docs):
        issues.append(Issue(seen.get(cycle[0], cycle[0]), "warning", "cykl zależności: " + " → ".join(cycle + [cycle[0]])))
    return issues


def dependency_graph(docs: list[Document]) -> dict[str, list[str]]:
    """id -> lista id dokumentów, które od niego zależą (krawędzie odwrócone do kaskady)."""
    dependents: dict[str, list[str]] = {}
    for d in docs:
        deps = d.meta.get("depends_on")
        if isinstance(deps, list):
            for dep in deps:
                if isinstance(dep, str):
                    dependents.setdefault(dep, []).append(d.id)
    return dependents


def find_cycles(docs: list[Document]) -> list[list[str]]:
    deps = {d.id: [x for x in (d.meta.get("depends_on") or []) if isinstance(x, str)] for d in docs if isinstance(d.meta.get("depends_on") or [], list)}
    cycles: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> None:
        state[n] = 1
        stack.append(n)
        for m in deps.get(n, []):
            if state.get(m) == 1:
                cyc = stack[stack.index(m):]
                if sorted(cyc) not in [sorted(c) for c in cycles]:
                    cycles.append(list(cyc))
            elif m in deps and state.get(m) is None:
                visit(m)
        stack.pop()
        state[n] = 2

    for n in deps:
        if state.get(n) is None:
            visit(n)
    return cycles


def ensure_qmd_block(text: str) -> str:
    """Dopisuje/poprawia blok qmd.metadata na podstawie status i category (edycja tekstowa nagłówka)."""
    from .frontmatter import parse, split

    raw, body = split(text)
    if raw is None:
        return text
    meta, _ = parse(text)
    want = {k: meta[k] for k in MIRRORED if meta.get(k)}
    if not want:
        return text
    lines = raw.splitlines()
    # usuń istniejący blok qmd: (i jego wcięte linie), dopisz świeży na końcu
    out, skip = [], False
    for ln in lines:
        if re.match(r"^qmd\s*:", ln):
            skip = True
            continue
        if skip and (ln.startswith((" ", "\t")) or not ln.strip()):
            continue
        skip = False
        out.append(ln)
    out += ["qmd:", "  metadata:"] + [f"    {k}: {v}" for k, v in want.items()]
    return "---\n" + "\n".join(out) + "\n---\n" + body
