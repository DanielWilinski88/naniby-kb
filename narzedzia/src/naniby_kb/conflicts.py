"""Linter sprzeczności (FR-05.5): podobne dokumenty kanonu i rozbieżne liczby.

Domyślnie w całości lokalnie, bez wysyłania treści na zewnątrz: podobieństwo TF-IDF
(cosinus) i porównanie zdań z liczbami (ceny, limity, czasy). Tylko podpowiedź do PR,
nie blokuje scalenia (BRD v0.3, ryzyko „ślepoty na alerty”).
Opcjonalnie lokalny LLM przez Ollamę (--llm ollama), nigdy w CI.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .config import KANON, load_paths
from .frontmatter import Document, iter_documents
from .gitutil import git

TOP_K = 5
MIN_SIMILARITY = 0.12
STEM = 6  # prymitywny stemming: pierwsze 6 liter łapie odmianę (abonament/abonamentu)
WORD = re.compile(r"[^\W\d_]{3,}", re.U)
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
STOP = set("""
oraz jest są być może także tylko przez przy jako który która które których jego jej ich nie tak dla lub albo czy
się sie ten tej tym tego the and for with that this from are was dokument dokumentu treść tytuł
""".split())


def stems(text: str) -> list[str]:
    return [w[:STEM] for w in (m.group(0).lower() for m in WORD.finditer(text)) if w not in STOP]


def doc_text(d: Document) -> str:
    return f"{d.meta.get('title', '')} {d.meta.get('summary', '')} {d.body}"


class Tfidf:
    def __init__(self, docs: list[Document]) -> None:
        self.docs = docs
        tfs = [Counter(stems(doc_text(d))) for d in docs]
        df = Counter(t for tf in tfs for t in tf)
        n = len(docs)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vecs = [self._vec(tf) for tf in tfs]

    def _vec(self, tf: Counter) -> dict[str, float]:
        v = {t: c * self.idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def similar(self, i: int, k: int = TOP_K, min_sim: float = MIN_SIMILARITY) -> list[tuple[Document, float]]:
        vi = self.vecs[i]
        scored = []
        for j, vj in enumerate(self.vecs):
            if j == i:
                continue
            s = sum(x * vj.get(t, 0.0) for t, x in vi.items())
            if s >= min_sim:
                scored.append((self.docs[j], s))
        scored.sort(key=lambda x: -x[1])
        same_cat = [x for x in scored if x[0].meta.get("category") == self.docs[i].meta.get("category")]
        # Mniej fałszywych alarmów: najpierw ten sam obszar (kategoria), reszta tylko gdy brak.
        return (same_cat or scored)[:k]


@dataclass
class Fact:
    sentence: str
    numbers: frozenset[str]
    words: frozenset[str]


def facts(body: str) -> list[Fact]:
    out = []
    for raw in re.split(r"(?<=[.!?])\s+|\n+", body):
        s = raw.strip(" -*#|\t")
        nums = frozenset(n.replace(",", ".") for n in NUMBER.findall(s))
        if nums and len(s) > 8:
            out.append(Fact(s, nums, frozenset(stems(s))))
    return out


@dataclass
class Finding:
    other: str
    similarity: float
    mismatches: list[tuple[str, str]] = field(default_factory=list)  # (zdanie w zmienionym, zdanie w innym)


def compare(changed: Document, other: Document, sim: float) -> Finding:
    f = Finding(other.path, round(sim, 2))
    for a in facts(changed.body):
        for b in facts(other.body):
            shared = a.words & b.words
            if len(shared) >= 2 and a.numbers != b.numbers and not (a.numbers <= b.numbers or b.numbers <= a.numbers):
                f.mismatches.append((a.sentence, b.sentence))
    f.mismatches = f.mismatches[:5]
    return f


def changed_canon(repo: Path, base: str) -> list[str]:
    out = git(repo, "diff", "--name-only", "--diff-filter=AMR", base, "--", KANON)
    return [p for p in out.splitlines() if p.endswith(".md") and not p.endswith("README.md")]


def analyze(repo: Path, base: str) -> dict[str, list[Finding]]:
    docs = [d for d in iter_documents(repo, (KANON,)) if not d.errors]
    if not docs:
        return {}
    index = {d.path: i for i, d in enumerate(docs)}
    model = Tfidf(docs)
    result = {}
    for path in changed_canon(repo, base):
        i = index.get(path)
        if i is None:
            continue
        result[path] = [compare(docs[i], other, s) for other, s in model.similar(i)]
    return result


def ollama_review(changed: Document, others: list[Document], model: str, url: str = "http://localhost:11434") -> str:
    """Lokalny LLM (Ollama). Dokumenty z sensitive: true nie są wysyłane nawet lokalnie bez potrzeby."""
    pool = [o for o in others if o.meta.get("sensitive") is not True]
    if changed.meta.get("sensitive") is True:
        return "pominięto: dokument oznaczony sensitive: true"
    ctx = "\n\n".join(f"### {o.path}\n{o.body[:3000]}" for o in pool)
    prompt = (
        "Porównaj ZMIENIONY dokument z pozostałymi dokumentami kanonu Naniby. Wypisz tylko konkretne sprzeczności "
        "(ceny, limity, liczby, założenia UX, zasady). Dla każdej: cytat z obu stron i plik. Jeśli brak, napisz: brak.\n\n"
        f"## ZMIENIONY: {changed.path}\n{changed.body[:4000]}\n\n## POZOSTAŁE\n{ctx}"
    )
    req = urllib.request.Request(f"{url}/api/generate", data=json.dumps({"model": model, "prompt": prompt, "stream": False}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return str(json.loads(r.read().decode()).get("response", "")).strip()


def markdown(result: dict[str, list[Finding]], llm: dict[str, str] | None = None) -> str:
    if not result:
        return ""
    lines = ["<!-- naniby-kb:sprzecznosci -->", "### Linter sprzeczności (podpowiedź, nie blokuje)", ""]
    for path, findings in result.items():
        lines.append(f"**`{path}`**: najbardziej podobne dokumenty kanonu:")
        if not findings:
            lines.append("- brak podobnych dokumentów powyżej progu")
        for f in findings:
            lines.append(f"- `{f.other}` (podobieństwo {f.similarity})")
            for a, b in f.mismatches:
                lines.append(f"  - ⚠️ inne liczby: „{a}” vs „{b}”")
        if llm and path in llm:
            lines += ["", "<details><summary>Lokalny LLM</summary>", "", llm[path], "", "</details>"]
        lines.append("")
    lines.append("_Liczby porównywane w zdaniach o wspólnych słowach. Sprawdź ręcznie; fałszywe alarmy są możliwe._")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Szuka potencjalnych sprzeczności zmienionych dokumentów kanonu (FR-05.5).")
    ap.add_argument("--base", required=True, help="np. origin/main")
    ap.add_argument("--markdown", type=Path, help="zapisz raport Markdown (komentarz do PR)")
    ap.add_argument("--llm", choices=["ollama"], help="dodatkowa ocena lokalnym LLM (tylko lokalnie, nie w CI)")
    ap.add_argument("--model", default="qwen2.5:7b", help="model Ollamy")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    repo = load_paths().docs
    result = analyze(repo, a.base)
    llm = None
    if a.llm == "ollama" and result:
        docs = {d.path: d for d in iter_documents(repo, (KANON,))}
        llm = {p: ollama_review(docs[p], [docs[f.other] for f in fs], a.model) for p, fs in result.items()}
    report = markdown(result, llm)
    if a.markdown:
        a.markdown.write_text(report, encoding="utf-8")
    print(report or "Brak zmienionych dokumentów w kanon/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
