"""Propagacja efektu domina (FR-05.4): needs_review: true w dokumentach zależnych.

Wyzwalacz: dokument zmienia status na superseded/archive, opuszcza kanon (przeniesienie,
usunięcie) albo jego treść w kanon/ się zmienia (sama zmiana nagłówka się nie liczy).
Zależni: wszyscy, którzy mają jego id w depends_on, także pośrednio (domino).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from .config import ALL_COLLECTIONS, KANON, load_paths
from .frontmatter import Document, from_text, iter_documents, set_field
from .gitutil import git, show_files

HISTORICAL = ("superseded", "archive")


@dataclass
class Trigger:
    id: str
    path: str
    why: str


@dataclass
class Flag:
    path: str
    id: str
    because: list[str] = field(default_factory=list)  # łańcuch od wyzwalacza
    already: bool = False


def _norm(body: str) -> str:
    return " ".join(body.split())


def _top(path: str | None) -> str:
    return (path or "").split("/", 1)[0]


def find_triggers(repo: Path, base: str) -> list[Trigger]:
    out = git(repo, "diff", "--name-status", "-M", base, "--", *ALL_COLLECTIONS)
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        status = parts[0][0]
        old, new = (parts[1], parts[2]) if status in "RC" else (parts[1], parts[1])
        if old.endswith(".md") or new.endswith(".md"):
            rows.append((status, old, new))
    olds = show_files(repo, base, [o for s, o, _ in rows if s != "A"])
    triggers: list[Trigger] = []
    for status, old_path, new_path in rows:
        old = from_text(old_path, olds[old_path]) if status != "A" and olds.get(old_path) is not None else None
        new_file = repo / new_path
        new = from_text(new_path, new_file.read_text(encoding="utf-8")) if status != "D" and new_file.is_file() else None
        t = _classify(old, new, old_path, new_path)
        if t:
            triggers.append(t)
    return triggers


def _classify(old: Document | None, new: Document | None, old_path: str, new_path: str) -> Trigger | None:
    if old is None:
        return None  # nowy dokument: nikt jeszcze od niego nie zależy w sensie zmiany
    if new is None:
        return Trigger(old.id, old_path, "usunięty") if _top(old_path) == KANON else None
    if new.status in HISTORICAL and old.status not in HISTORICAL:
        return Trigger(new.id, new_path, f"status zmieniony na {new.status}")
    if _top(old_path) == KANON and _top(new_path) != KANON:
        return Trigger(new.id, new_path, "przeniesiony poza kanon")
    if _top(new_path) == KANON and _norm(old.body) != _norm(new.body):
        return Trigger(new.id, new_path, "zmiana treści w kanonie")
    return None


def cascade(docs: list[Document], triggers: list[Trigger]) -> list[Flag]:
    by_id = {d.id: d for d in docs}
    dependents: dict[str, list[str]] = {}
    for d in docs:
        for dep in d.meta.get("depends_on") or []:
            if isinstance(dep, str):
                dependents.setdefault(dep, []).append(d.id)
    trigger_ids = {t.id for t in triggers}
    flags: dict[str, Flag] = {}
    queue = deque((t.id, [f"{t.id} ({t.why})"]) for t in triggers)
    while queue:
        cur, chain = queue.popleft()
        for dep_id in dependents.get(cur, []):
            if dep_id in trigger_ids or dep_id in flags:
                continue
            d = by_id.get(dep_id)
            if d is None or d.status in HISTORICAL:
                continue
            flags[dep_id] = Flag(d.path, dep_id, chain, already=d.meta.get("needs_review") is True)
            queue.append((dep_id, chain + [dep_id]))
    return list(flags.values())


def apply(repo: Path, flags: list[Flag]) -> list[str]:
    changed = []
    for f in flags:
        if f.already:
            continue
        p = repo / f.path
        p.write_text(set_field(p.read_text(encoding="utf-8"), "needs_review", "true"), encoding="utf-8")
        changed.append(f.path)
    return changed


def markdown(triggers: list[Trigger], flags: list[Flag]) -> str:
    if not triggers:
        return ""
    lines = ["<!-- naniby-kb:kaskada -->", "### Efekt domina (depends_on)", ""]
    lines += [f"- Zmiana: **{t.id}** (`{t.path}`): {t.why}" for t in triggers]
    if not flags:
        lines += ["", "Żaden dokument nie zależy od zmienionych. Nic do oznaczenia."]
        return "\n".join(lines)
    lines += ["", "Oznaczone `needs_review: true` (sprawdź, czy nadal są aktualne, potem usuń flagę):", ""]
    for f in flags:
        note = " (już było oznaczone)" if f.already else ""
        lines.append(f"- `{f.path}` ← {' → '.join(f.because)}{note}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Oznacza needs_review w dokumentach zależnych od zmienionych (FR-05.4).")
    ap.add_argument("--base", required=True, help="commit/gałąź odniesienia, np. origin/main")
    ap.add_argument("--apply", action="store_true", help="zapisz needs_review: true w plikach")
    ap.add_argument("--markdown", type=Path, help="zapisz raport Markdown (komentarz do PR)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    repo = load_paths().docs
    triggers = find_triggers(repo, a.base)
    flags = cascade(list(iter_documents(repo, ALL_COLLECTIONS)), triggers)
    changed = apply(repo, flags) if a.apply else []
    report = markdown(triggers, flags)
    if a.markdown:
        a.markdown.write_text(report, encoding="utf-8")
    print(json.dumps({"triggers": [t.__dict__ for t in triggers], "flags": [f.__dict__ for f in flags], "changed": changed},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
