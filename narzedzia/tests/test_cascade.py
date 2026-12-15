from conftest import commit_file, doc, run_git

from naniby_kb import cascade, conflicts
from naniby_kb.config import ALL_COLLECTIONS
from naniby_kb.frontmatter import from_text, iter_documents
from naniby_kb.schema import validate_repo


def add_dependents(kb):
    commit_file(kb, "kanon/logowanie-rodzica.md", doc("logowanie-rodzica", "Logowanie rodzica", "canonical",
                "Ekran logowania wysyła magic link.", category="spec", depends_on="[architektura-auth]"), "dep1")
    commit_file(kb, "robocze/onboarding-v2.md", doc("onboarding-v2", "Onboarding v2", "draft",
                "Po logowaniu rodzic wybiera wiek.", depends_on="[logowanie-rodzica]"), "dep2")
    commit_file(kb, "robocze/inne.md", doc("inne", "Inne", "draft", "Bez zależności.", depends_on="[cennik]"), "dep3")
    run_git(kb, "push", "-q", "origin", "main")


def run(kb):
    triggers = cascade.find_triggers(kb, "origin/main")
    flags = cascade.cascade(list(iter_documents(kb, ALL_COLLECTIONS)), triggers)
    return triggers, flags, cascade.apply(kb, flags)


def test_superseded_flags_dependents_transitively(kb):
    """Kryterium akceptacji v0.3: architektura-auth → superseded oznacza zależne."""
    add_dependents(kb)
    p = kb / "kanon" / "architektura-auth.md"
    p.write_text(doc("architektura-auth", "Architektura logowania", "superseded", "Stare.", category="spec",
                     superseded_by='"cennik"'), encoding="utf-8")
    triggers, flags, changed = run(kb)
    assert [t.id for t in triggers] == ["architektura-auth"] and "superseded" in triggers[0].why
    assert set(changed) == {"kanon/logowanie-rodzica.md", "robocze/onboarding-v2.md"}
    for path in changed:
        d = from_text(path, (kb / path).read_text(encoding="utf-8"))
        assert d.meta["needs_review"] is True
        assert d.meta["qmd"]["metadata"]["status"]  # reszta nagłówka nietknięta
    chain = next(f for f in flags if f.id == "onboarding-v2").because
    assert chain[0].startswith("architektura-auth") and chain[-1] == "logowanie-rodzica"
    assert "inne" not in {f.id for f in flags}
    md = cascade.markdown(triggers, flags)
    assert "naniby-kb:kaskada" in md and "robocze/onboarding-v2.md" in md


def test_body_change_in_canon_triggers_but_header_only_does_not(kb):
    add_dependents(kb)
    p = kb / "kanon" / "architektura-auth.md"
    original = p.read_text(encoding="utf-8")
    p.write_text(original.replace('updated: "2026-12-01"', 'updated: "2026-12-15"'), encoding="utf-8")
    assert run(kb)[0] == []
    p.write_text(original.replace("magic link", "hasło"), encoding="utf-8")
    triggers, _, changed = run(kb)
    assert triggers[0].why == "zmiana treści w kanonie" and "kanon/logowanie-rodzica.md" in changed


def test_moving_out_of_canon_and_already_flagged(kb):
    add_dependents(kb)
    lr = kb / "kanon" / "logowanie-rodzica.md"
    from naniby_kb.frontmatter import set_field
    lr.write_text(set_field(lr.read_text(encoding="utf-8"), "needs_review", "true"), encoding="utf-8")
    run_git(kb, "mv", "kanon/architektura-auth.md", "archiwum/architektura-auth.md")
    triggers, flags, changed = run(kb)
    assert triggers and triggers[0].id == "architektura-auth"
    assert next(f for f in flags if f.id == "logowanie-rodzica").already
    assert changed == ["robocze/onboarding-v2.md"]


def test_schema_depends_on_rules(kb):
    docs = [
        from_text("robocze/a.md", doc("a", "A", "draft", "x", depends_on="[b]")),
        from_text("robocze/b.md", doc("b", "B", "draft", "x", depends_on="[a]")),
        from_text("robocze/c.md", doc("c", "C", "draft", "x", depends_on="[nie-ma]", needs_review="tak")),
    ]
    msgs = [i.message for i in validate_repo(docs)]
    assert any("cykl zależności" in m for m in msgs)
    assert any("nieistniejący dokument 'nie-ma'" in m for m in msgs)
    assert any("needs_review" in m for m in msgs)


def test_conflict_linter_finds_price_mismatch(kb):
    commit_file(kb, "kanon/plany.md", doc("plany", "Plany abonamentu", "canonical",
                "Plan premium: abonament kosztuje 39 zł miesięcznie. Limit premium to 10 historii dziennie.", category="spec"), "plany")
    run_git(kb, "push", "-q", "origin", "main")
    p = kb / "kanon" / "cennik.md"
    p.write_text(p.read_text(encoding="utf-8").replace("29 zł", "35 zł"), encoding="utf-8")
    result = conflicts.analyze(kb, "origin/main")
    findings = result["kanon/cennik.md"]
    assert findings[0].other == "kanon/plany.md"
    assert any("35 zł" in a and "39 zł" in b for a, b in findings[0].mismatches)
    assert "naniby-kb:sprzecznosci" in conflicts.markdown(result)


def test_conflict_linter_ollama(monkeypatch, kb):
    seen = {}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"response": "brak"}'

    def fake(req, timeout):
        seen["url"] = req.full_url
        return R()

    monkeypatch.setattr(conflicts.urllib.request, "urlopen", fake)
    docs = list(iter_documents(kb, ("kanon",)))
    assert conflicts.ollama_review(docs[0], docs[1:], "m") == "brak"
    assert seen["url"].startswith("http://localhost:11434")
    secret = from_text("kanon/x.md", doc("x", "X", "canonical", "tajne", sensitive="true"))
    assert "sensitive" in conflicts.ollama_review(secret, docs, "m")
