"""Eksporter metryk (BRD v0.4 FR-08.2): agregaty → metrics/RRRR-MM-DD-summary.md.

Szkielet do startu produkcji: źródłem jest plik JSON z agregatami (np. wynik zapytania
SQL uruchomionego tam, gdzie jest dostęp do bazy). Podłączenie bazy PRD to osobna decyzja.
Ochrona prywatności po stronie eksportera: tylko agregaty, małe komórki ukryte (k-anonimowość),
skan PII przed zapisem (NFR-03c).

Format wejścia:
{"date": "2026-12-15", "sections": {"Aktywność": [{"metric": "Aktywne rodziny", "value": 120, "n": 120}]}}
`n` = liczba osób stojących za wartością; gdy n < K_MIN, wartość jest ukrywana.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Protocol

from .config import METRICS, load_paths
from .pii import scan_text

K_MIN = 5
SECTIONS = ("Aktywność", "Lejek", "Błędy", "Zasoby")


class Source(Protocol):
    def fetch(self, day: dt.date) -> dict[str, Any]: ...


class JsonFileSource:
    def __init__(self, path: Path) -> None:
        self.path = path

    def fetch(self, day: dt.date) -> dict[str, Any]:
        return json.loads(self.path.read_text(encoding="utf-8"))


class ExportError(ValueError):
    pass


def _cell(row: dict[str, Any]) -> str:
    n = row.get("n")
    if isinstance(n, int) and n < K_MIN:
        return f"<{K_MIN}"
    v = row.get("value")
    if not isinstance(v, (int, float)):
        raise ExportError(f"metryka {row.get('metric')!r}: wartość musi być liczbą (agregat), jest {type(v).__name__}")
    # Bez separatorów tysięcy: „123 456 789” wyglądałoby dla skanera PII jak numer telefonu.
    return f"{v:.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def render(data: dict[str, Any], day: dt.date) -> str:
    lines = ["---", f'id: "metrics-{day.isoformat()}"', f'title: "Metryki produktu {day.isoformat()}"',
             f'created: "{day.isoformat()}"', f'updated: "{day.isoformat()}"', 'author: "naniby-kb-metrics"',
             "category: research", 'summary: "Dzienne zanonimizowane agregaty z produkcji."', "status: canonical",
             "qmd:", "  metadata:", "    status: canonical", "    category: research", "---", "",
             f"# Metryki produktu {day.isoformat()}", ""]
    sections = data.get("sections") or {}
    for name in [*SECTIONS, *[s for s in sections if s not in SECTIONS]]:
        rows = sections.get(name)
        if not rows:
            continue
        lines += [f"## {name}", "", "| Metryka | Wartość | Jednostka |", "|---|---:|---|"]
        for r in rows:
            label = str(r.get("metric", "")).replace("|", "/")
            lines.append(f"| {label} | {_cell(r)} | {str(r.get('unit', '')).replace('|', '/')} |")
        lines.append("")
    lines.append(f"_Komórki z mniej niż {K_MIN} osobami ukryte. Źródło: eksporter naniby-kb-metrics._")
    return "\n".join(lines) + "\n"


def export(repo: Path, source: Source, day: dt.date) -> Path:
    text = render(source.fetch(day), day)
    rel = f"{METRICS}/{day.isoformat()}-summary.md"
    findings = scan_text(rel, text)
    if findings:
        kinds = ", ".join(sorted({f.kind for f in findings}))
        raise ExportError(f"eksport zatrzymany: wykryto możliwe dane osobowe ({kinds}); nic nie zapisano")
    out = repo / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Zapisuje dzienne zanonimizowane metryki do metrics/ (FR-08.2).")
    ap.add_argument("--z-pliku", type=Path, required=True, help="plik JSON z agregatami (format w docstringu modułu)")
    ap.add_argument("--data", type=dt.date.fromisoformat, default=None, help="dzień RRRR-MM-DD (domyślnie wczoraj)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    day = a.data or (dt.date.today() - dt.timedelta(days=1))
    try:
        out = export(load_paths().docs, JsonFileSource(a.z_pliku), day)
    except (ExportError, json.JSONDecodeError) as exc:
        print(f"[ERR] {exc}", file=sys.stderr)
        return 1
    print(f"Zapisano {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
