"""Etap 4.2: code_refs, wykrywanie dryfu, prepare_dev_context."""
import datetime as dt

from conftest import commit_file, doc, needs_model, run_git
from test_server import call

from naniby_kb import doctor, drift, reindex
from naniby_kb.config import ALL_COLLECTIONS, load_paths
from naniby_kb.frontmatter import from_text, iter_documents
from naniby_kb.schema import validate_document

TODAY = dt.date.today().isoformat()


def add_billing_spec(kb, updated="2026-12-01", refs="[apps/api/src/billing.ts, docs/specs/billing.md]"):
    commit_file(kb, "kanon/platnosci.md", doc("platnosci", "Płatności za abonament", "canonical",
                "## Checkout\n\nRodzic płaci za abonament przez checkout. Cena z cennika.\n\n## Zwroty\n\nZwrot w 14 dni.",
                category="spec", updated=updated, code_refs=refs), "platnosci")


def test_schema_code_refs():
    ok = doc("a", "A", "draft", "x", code_refs="[apps/api/src/x.ts]")
    assert [i for i in validate_document(from_text("robocze/a.md", ok)) if i.level == "error"] == []
    for bad in ("apps/x.ts", "[/etc/passwd]", "[../poza.ts]"):
        issues = validate_document(from_text("robocze/a.md", doc("a", "A", "draft", "x", code_refs=bad)))
        assert any("code_refs" in i.message for i in issues), bad


def test_drift_detected_after_code_change(kb, code_repo):
    add_billing_spec(kb)
    docs = list(iter_documents(kb, ALL_COLLECTIONS))
    found = drift.detect(docs, code_repo)
    assert [x.path for x in found] == ["kanon/platnosci.md"]  # commity fixtury są z dziś, po updated 2026-12-01
    assert {c["message"] for c in found[0].commits} == {"spec", "code"}
    changed = drift.apply(kb, found)
    assert changed == ["kanon/platnosci.md"]
    assert from_text("x", (kb / "kanon/platnosci.md").read_text(encoding="utf-8")).meta["needs_review"] is True


def test_no_drift_when_doc_reviewed_after_change(kb, code_repo):
    add_billing_spec(kb, updated=TODAY)
    assert drift.detect(list(iter_documents(kb, ALL_COLLECTIONS)), code_repo) == []


def test_missing_refs_and_doctor(kb, code_repo):
    add_billing_spec(kb, refs="[apps/api/src/billing.ts, apps/api/src/usuniety.ts]")
    docs = list(iter_documents(kb, ALL_COLLECTIONS))
    assert drift.missing_refs(docs, code_repo) == [("kanon/platnosci.md", "apps/api/src/usuniety.ts")]
    rep = doctor.Report()
    doctor.check_code_refs(rep, load_paths())
    assert rep.results[0].level == "WARN" and "usuniety.ts" in rep.results[0].detail
    md = drift.markdown(drift.detect(docs, code_repo), drift.missing_refs(docs, code_repo))
    assert "usuniety.ts" in md and "Dryf kodu" in md


def test_drift_cli(kb, code_repo, tmp_path):
    add_billing_spec(kb)
    out = tmp_path / "r.md"
    assert drift.main(["--apply", "--markdown", str(out)]) == 0
    assert "kanon/platnosci.md" in out.read_text(encoding="utf-8")


@needs_model
def test_prepare_dev_context(indexed_kb, code_repo):
    kb = indexed_kb
    add_billing_spec(kb)
    commit_file(code_repo, ".ai/decisions/ADR-0009-billing.md",
                "# ADR-0009: Billing\n\n## Decyzja\n\nLogika płatności w `apps/api/src/billing.ts`, checkout przez Stripe.\n", "adr billing")
    commit_file(kb, "archiwum/platnosci-sms.md", doc("platnosci-sms", "Płatności SMS", "archive",
                "Płatności za abonament przez SMS premium. Odrzucone.", category="decision", reason='"Za drogie i niedozwolone dla dzieci."'), "arch")
    reindex.run(load_paths(), log=lambda _m: None)
    res, elapsed = call("prepare_dev_context", {"feature_topic": "checkout płatności za abonament", "keywords": "checkout billing płatności"})
    assert not res.is_error, res.content
    out = res.structured_content
    brief = out["brief"]
    assert "kanon/platnosci.md" in out["sources"]["kanon"]
    assert "Rodzic płaci za abonament przez checkout" in brief
    assert any("billing" in p for p in out["sources"]["kod"])
    assert "Za drogie" in brief  # ostrzeżenie z archiwum
    files = {f["path"]: f for f in out["files"]}
    assert files["apps/api/src/billing.ts"]["exists"] == "tak"
    assert out["approx_tokens"] <= 4000
    print(f"prepare_dev_context: {elapsed:.2f}s, ~{out['approx_tokens']} tokenów")
    assert elapsed < 10  # z zimnym startem dwóch procesów qmd; NFR-02c (5 s) dotyczy ciepłego serwera
    res, elapsed = call("prepare_dev_context", {"feature_topic": "zwroty pieniędzy"})
    assert not res.is_error


def test_best_sections_budget():
    from naniby_kb.devcontext import MAX_CHARS, _fit, best_sections

    body = "## A\n\nnic\n\n## Cennik\n\nabonament kosztuje dużo\n\n## C\n\n" + "x " * 5000
    out = best_sections(body, "ile kosztuje abonament", k=1)
    assert out.startswith("## Cennik")
    assert len(_fit("y" * (MAX_CHARS * 2))) <= MAX_CHARS + 200
