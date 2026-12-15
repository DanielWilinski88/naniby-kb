"""Walidacja PII (BRD v0.4 NFR-03c): metrics/ i feedback/ bez danych osobowych i sekretów.

Wzorce celowo szerokie: lepiej zablokować i poprawić eksport, niż wpuścić dane do Git
(historii Git nie da się łatwo wyczyścić).
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import PII_DIRS, load_paths

PATTERNS: dict[str, re.Pattern[str]] = {
    "e-mail": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "adres IPv4": re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
    "adres IPv6": re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){4,7}[0-9a-fA-F]{1,4}\b"),
    "UUID (identyfikator)": re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
    "token JWT": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
    "klucz API": re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{8,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    "długi sekret (hex/base64)": re.compile(r"\b[A-Fa-f0-9]{32,}\b|\b[A-Za-z0-9+/]{40,}={0,2}"),
    "numer telefonu": re.compile(r"(?<![\d.])(?:\+48[ -]?)?\d{3}[ -]\d{3}[ -]\d{3}(?![\d.])"),
    "identyfikator użytkownika": re.compile(r"\b(?:user|child|parent|account|uzytkownik|dziecko|rodzic)[_-]?id\s*[:=]\s*\S+", re.I),
}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    excerpt: str


def scan_text(path: str, text: str) -> list[Finding]:
    found = []
    for n, line in enumerate(text.splitlines(), start=1):
        for kind, pat in PATTERNS.items():
            m = pat.search(line)
            if m:
                # Nie powtarzamy całej wartości w raporcie (mógłby trafić do logów CI).
                v = m.group(0)
                found.append(Finding(path, n, kind, v[:3] + "…" if len(v) > 3 else "…"))
    return found


def scan_repo(repo: Path, dirs: tuple[str, ...] = PII_DIRS) -> list[Finding]:
    out = []
    for d in dirs:
        base = repo / d
        if base.is_dir():
            for p in sorted(base.rglob("*")):
                if p.is_file() and p.name != "README.md" and p.suffix.lower() in (".md", ".csv", ".json", ".txt"):
                    out += scan_text(p.relative_to(repo).as_posix(), p.read_text(encoding="utf-8", errors="replace"))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Blokuje dane osobowe i sekrety w metrics/ i feedback/ (NFR-03c).")
    ap.add_argument("--github", action="store_true", help="adnotacje GitHub Actions")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    findings = scan_repo(load_paths().docs)
    for f in findings:
        msg = f"możliwe dane osobowe/sekret: {f.kind} ({f.excerpt})"
        print(f"::error file={f.path},line={f.line}::{msg}" if a.github else f"{f.path}:{f.line}: {msg}")
    print(f"PII: {len(findings)} problem(ów) w {', '.join(PII_DIRS)}.")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
