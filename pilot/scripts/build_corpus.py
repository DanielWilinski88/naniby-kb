"""Build the pilot knowledge-base sample from the yoomi repo (read-only source).

Copies selected Markdown files into kb/{kanon,robocze,archiwum}/ and prepends the
BRD v0.2 YAML front matter (FR-01.3). Filterable fields are mirrored under
qmd.metadata so qmd can filter by status/category.
Status rules here are a PILOT HEURISTIC standing in for human curation.
"""
import json, re, subprocess, sys
from pathlib import Path

SRC = Path(sys.argv[1])          # yoomi checkout
OUT = Path(sys.argv[2])          # kb root
N_PLANS = int(sys.argv[3]) if len(sys.argv) > 3 else 60
N_REVIEWS = int(sys.argv[4]) if len(sys.argv) > 4 else 40

# Curation decisions taken from the source itself (ADR-0009 §Konsekwencje)
SUPERSEDED = {"ADR-0001": "ADR-0009", "ADR-0003": "ADR-0009",
              # ADR-0026 header: "Supersedes resume rules from F1.5-01 (24 h, expiresAt, ...)"
              "2026-09-18-f1.5-01-journey-filter-session-resume-design": "ADR-0026",
              "2026-09-18-journey-filter-and-session-resume-design": "ADR-0026"}
STATUS_DIR = {"canonical": "kanon", "draft": "robocze", "unreviewed": "robocze",
              "superseded": "archiwum", "archive": "archiwum"}

def git(*a):
    return subprocess.run(["git", "-C", str(SRC), *a], capture_output=True, text=True).stdout.strip()

def strip_fm(text):
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            return text[end + 4:].lstrip("\n")
    return text

def title_of(body, fallback):
    m = re.search(r"^#\s+(.+)$", body, re.M)
    return m.group(1).strip() if m else fallback

SUMMARY_HEADINGS = r"^##+\s*(Cel|Goal|Kontekst|Context|Problem|Decyzja|Decision|Podsumowanie|Summary|Overview)\b.*$"

def summary_of(body):
    """Extractive stand-in for the LLM summary: first prose paragraph of the goal/context section."""
    m = re.search(SUMMARY_HEADINGS, body, re.M | re.I)
    part = body[m.end():] if m else body
    paras = [p.strip() for p in re.split(r"\n\s*\n", part)]
    for p in paras:
        if not p or p.startswith(("#", "|", "```", "---", "- ", "* ", "<")) or p.startswith("**") and len(p) < 80:
            continue
        p = re.sub(r"^>\s?", "", p, flags=re.M)
        p = re.sub(r"\s+", " ", p)
        if len(p) < 60:
            continue
        sents = re.split(r"(?<=[.!?])\s+", p)
        return " ".join(sents[:2])[:400]
    return ""

def yq(s):
    return json.dumps(s, ensure_ascii=False)

def meta(path):
    rel = str(path.relative_to(SRC))
    added = git("log", "--diff-filter=A", "--follow", "--format=%cs|%an", "--", rel).splitlines()
    created, author = added[-1].split("|", 1) if added else ("", "unknown")
    updated = git("log", "--format=%cs", "-1", "--", rel) or created
    return rel, created, updated, author

def select():
    d = SRC / ".ai/decisions"
    for p in sorted(d.glob("ADR-*.md")):
        yield p, "decision"
    specs = SRC / "docs/superpowers/specs"
    for p in sorted(specs.glob("*-design.md")):
        if p.exists():
            yield p, "spec"
    plans = sorted([p for p in (SRC / "docs/superpowers/plans").glob("*.md")] +
                   [p for p in specs.glob("*-plan.md") if p.exists()], key=lambda p: p.name)
    for p in (plans[-N_PLANS:] if N_PLANS else []):
        yield p, "plan"
    reviews = sorted(p for p in specs.glob("*-review.md") if p.exists())
    for p in reviews[-N_REVIEWS:]:
        yield p, "review"

def status_for(path, cat, body):
    adr = re.match(r"(ADR-\d{4})", path.name)
    key = adr.group(1) if adr else path.stem
    if key in SUPERSEDED:
        return "superseded", SUPERSEDED[key]
    if cat == "decision":
        return "canonical", None
    if cat == "review":
        return "archive", None
    return "draft", None

def main():
    n = 0
    for path, cat in select():
        raw = path.read_text(encoding="utf-8")
        body = strip_fm(raw)
        rel, created, updated, author = meta(path)
        status, sup_by = status_for(path, cat, body)
        title = title_of(body, path.stem)
        doc_id = path.stem[:80]
        lines = ["---", f"id: {yq(doc_id)}", f"title: {yq(title)}", f"created: {yq(created)}",
                 f"updated: {yq(updated)}", f"author: {yq(author)}", f"category: {cat}",
                 f"summary: {yq(summary_of(body))}", f"status: {status}"]
        if sup_by:
            lines.append(f"superseded_by: {yq(sup_by)}")
        lines.append(f"source: {yq('yoomi/' + rel)}")
        lines += ["qmd:", "  metadata:", f"    status: {status}", f"    category: {cat}"]
        lines += ["---", ""]
        dst = OUT / STATUS_DIR[status] / path.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("\n".join(lines) + body, encoding="utf-8")
        n += 1
    print(f"wrote {n} docs to {OUT}")

if __name__ == "__main__":
    main()
