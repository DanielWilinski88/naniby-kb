from conftest import doc

from naniby_kb.frontmatter import from_text
from naniby_kb.schema import ensure_qmd_block, validate_document, validate_repo


def errors(path, text):
    return [i.message for i in validate_document(from_text(path, text)) if i.level == "error"]


def test_valid_doc():
    assert errors("kanon/cennik.md", doc("cennik", "Cennik", "canonical", "x", category="spec")) == []


def test_status_must_match_directory():
    e = errors("kanon/cennik.md", doc("cennik", "Cennik", "draft", "x"))
    assert any("kanon/" in m for m in e)


def test_superseded_needs_pointer_and_qmd_block_mirrors():
    text = doc("stary", "Stary", "superseded", "x")
    assert any("superseded_by" in m for m in errors("archiwum/stary.md", text))
    bad = doc("a", "A", "draft", "x").replace("    status: draft", "    status: canonical")
    assert any("qmd.metadata.status" in m for m in errors("robocze/a.md", bad))


def test_missing_fields_bad_dates_and_yaml():
    assert any("summary" in m for m in errors("robocze/a.md", "---\nid: a\ntitle: A\ncreated: 2026-01-01\nupdated: wczoraj\nauthor: x\ncategory: note\nstatus: draft\n---\nx"))
    assert any("updated" in m for m in errors("robocze/a.md", "---\nid: a\ntitle: A\ncreated: 2026-01-01\nupdated: wczoraj\nauthor: x\ncategory: note\nstatus: draft\nsummary: s\n---\nx"))
    assert any("YAML" in m for m in errors("robocze/a.md", "---\nid: [a\n---\nx"))
    assert errors("robocze/a.md", "bez nagłówka") == ["brak nagłówka YAML (front matter między liniami ---)"]


def test_repo_duplicate_ids():
    docs = [from_text("robocze/a.md", doc("a", "A", "draft", "x")), from_text("robocze/b.md", doc("a", "B", "draft", "x"))]
    assert any("już użyte" in i.message for i in validate_repo(docs))


def test_ensure_qmd_block_adds_and_fixes():
    text = "---\nid: a\nstatus: draft\ncategory: note\n---\n# A\n"
    out = ensure_qmd_block(text)
    assert "qmd:\n  metadata:\n    status: draft\n    category: note\n---\n# A\n" in out
    stale = doc("a", "A", "draft", "x").replace("    status: draft", "    status: canonical")
    assert "    status: draft" in ensure_qmd_block(stale) and "canonical" not in ensure_qmd_block(stale)
