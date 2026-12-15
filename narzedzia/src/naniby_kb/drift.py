"""Most specyfikacja ↔ kod (BRD v0.4 FR-06.2, FR-06.3): code_refs i wykrywanie dryfu.

Dryf = commit w repo kodu dotykający ścieżki z code_refs, nowszy niż pole `updated`
dokumentu. Bez zapisanego stanu: po przeglądzie człowiek ustawia needs_review: false
i podbija `updated`, więc ten sam commit nie wraca jako alarm.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .config import ALL_COLLECTIONS, load_paths
from .frontmatter import Document, iter_documents, set_field
from .gitutil import try_git

SEP = "\x1f"


@dataclass
class Drift:
    path: str
    id: str
    since: str
    commits: list[dict[str, str]] = field(default_factory=list)
    already: bool = False


def code_refs(d: Document) -> list[str]:
    refs = d.meta.get("code_refs")
    return [r.replace("\\", "/").strip("/") for r in refs if isinstance(r, str) and r] if isinstance(refs, list) else []


def missing_refs(docs: list[Document], code: Path) -> list[tuple[str, str]]:
    """(dokument, ścieżka) dla code_refs, których nie ma w repo kodu (ryzyko „nieaktualne mapowania”)."""
    return [(d.path, r) for d in docs for r in code_refs(d) if not (code / r).exists()]


def _since(d: Document) -> str:
    v = d.meta.get("updated") or d.meta.get("created")
    if isinstance(v, dt.date):
        return v.isoformat()
    try:
        return dt.date.fromisoformat(str(v)).isoformat()
    except ValueError:
        return "1970-01-01"


def detect(docs: list[Document], code: Path, ref: str = "HEAD") -> list[Drift]:
    found = []
    for d in docs:
        refs = code_refs(d)
        if not refs or d.status in ("superseded", "archive"):
            continue
        since = _since(d)
        # Zmiany od dnia po `updated`: commit z tego samego dnia mógł być powodem aktualizacji dokumentu.
        after = (dt.date.fromisoformat(since) + dt.timedelta(days=1)).isoformat()
        out = try_git(code, "log", ref, f"--since={after} 00:00", "--no-merges", f"--format=%h{SEP}%aI{SEP}%an{SEP}%s",
                      "--", *refs) or ""
        commits = []
        for line in out.splitlines():
            sha, date, author, subject = line.split(SEP, 3)
            commits.append({"sha": sha, "date": date, "author": author, "message": subject})
        if commits:
            found.append(Drift(d.path, d.id, since, commits[:10], already=d.meta.get("needs_review") is True))
    return found


def apply(repo: Path, drifts: list[Drift]) -> list[str]:
    changed = []
    for x in drifts:
        if x.already:
            continue
        p = repo / x.path
        p.write_text(set_field(p.read_text(encoding="utf-8"), "needs_review", "true"), encoding="utf-8")
        changed.append(x.path)
    return changed


def markdown(drifts: list[Drift], missing: list[tuple[str, str]]) -> str:
    lines = []
    if drifts:
        lines += ["### Dryf kodu względem dokumentacji (code_refs)", ""]
        for x in drifts:
            note = " (już oznaczony)" if x.already else ""
            lines.append(f"- `{x.path}` (updated {x.since}){note}:")
            lines += [f"  - `{c['sha']}` {c['date'][:10]} {c['author']}: {c['message']}" for c in x.commits]
    if missing:
        lines += ["", "### code_refs wskazujące nieistniejące pliki", ""]
        lines += [f"- `{doc}` → `{ref}`" for doc, ref in missing]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Wykrywa zmiany w kodzie wskazanym przez code_refs, nowsze niż dokument (FR-06.3).")
    ap.add_argument("--code", type=Path, help="repo kodu (domyślnie CODE_REPO_PATH)")
    ap.add_argument("--ref", default="HEAD", help="gałąź/commit repo kodu, np. origin/main")
    ap.add_argument("--apply", action="store_true", help="ustaw needs_review: true w dokumentach z dryfem")
    ap.add_argument("--markdown", type=Path, help="zapisz raport Markdown")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    paths = load_paths()
    code = a.code or paths.code
    if code is None or not code.is_dir():
        print("[ERR] Podaj repo kodu: --code <ścieżka> albo CODE_REPO_PATH.", file=sys.stderr)
        return 2
    docs = list(iter_documents(paths.docs, ALL_COLLECTIONS))
    drifts = detect(docs, code, a.ref)
    missing = missing_refs(docs, code)
    changed = apply(paths.docs, drifts) if a.apply else []
    if a.markdown:
        a.markdown.write_text(markdown(drifts, missing), encoding="utf-8")
    print(json.dumps({"drift": [x.__dict__ for x in drifts], "missing_refs": missing, "changed": changed}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
