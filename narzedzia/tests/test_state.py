"""Etap 4.1: STATE.md, handoff, get_current_focus (kryterium akceptacji „Test Handoff”)."""
import threading

import pytest
from conftest import WSPOLNIK, commit_file, doc, run_git
from test_server import call

from naniby_kb import state
from naniby_kb.config import Paths, load_paths
from naniby_kb.frontmatter import set_field
from naniby_kb.gitutil import git


def clone_as_partner(tmp_path):
    other = tmp_path / "wspolnik"
    run_git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    run_git(other, "config", "user.name", WSPOLNIK[0])
    run_git(other, "config", "user.email", WSPOLNIK[1])
    return other


def test_sections_and_replace():
    text = "# S\n\n## A\n\nstare a\n\n## B\n\nb\n"
    assert state.sections(text) == {"A": "stare a", "B": "b"}
    out = state.replace_section(text, "A", "- nowe")
    assert state.sections(out) == {"A": "- nowe", "B": "b"}
    assert state.sections(state.replace_section(text, "B", "x"))["A"] == "stare a"
    with pytest.raises(state.StateError):
        state.replace_section(text, "C", "x")


def test_my_section_mapping(kb, tmp_path):
    assert state.my_section(load_paths()) == "Daniel"
    other = clone_as_partner(tmp_path)
    assert state.my_section(Paths(docs=other, code=None)) == "Wspólnik"  # brak dopasowania → sekcja z pustą listą


def test_handoff_context_lists_my_recent_commits(kb, code_repo):
    commit_file(kb, "robocze/dzis.md", doc("dzis", "Dziś", "draft", "x"), "Dzisiejsza notatka")
    ctx = state.handoff_context(load_paths())
    assert ctx["section"] == "W trakcie - Daniel"
    assert [c["message"] for c in ctx["kb_commits"]] == ["Dzisiejsza notatka"]  # stare commity (12-10) poza 24 h
    assert {c["message"] for c in ctx["code_commits"]} == {"adr", "spec", "code"}


def test_handoff_writes_only_my_section_and_partner_sees_it(kb, tmp_path):
    (kb / "robocze" / "w-toku.md").write_text("niezapisane", encoding="utf-8")
    res, _ = call("handoff", {"section_text": "- **Zrobione:** cennik v2\n- **Następne:** onboarding"})
    assert not res.is_error, res.content
    assert res.structured_content["pushed"]
    # lokalnie: main przesunięty (był czysty STATE.md), praca w toku nietknięta
    assert "cennik v2" in (kb / "STATE.md").read_text(encoding="utf-8")
    assert (kb / "robocze" / "w-toku.md").read_text(encoding="utf-8") == "niezapisane"
    remote_state = git(kb, "show", "origin/main:STATE.md")
    secs = state.sections(remote_state)
    assert "cennik v2" in secs["W trakcie - Daniel"]
    assert secs["W trakcie - Wspólnik"] == "- (uzupełni handoff)"
    assert git(kb, "diff", "--name-only", "HEAD~1", "HEAD").split() == ["STATE.md"]
    # drugi komputer: get_current_focus widzi stan (po fetch, bez Pull)
    other = clone_as_partner(tmp_path)
    run_git(other, "reset", "-q", "--hard", "HEAD~1")
    focus = state.current_focus(Paths(docs=other, code=None))
    assert "cennik v2" in focus["sections"]["W trakcie - Daniel"]
    assert focus["local_behind_by"] == 1


def test_handoff_race_with_partner_retries(kb, tmp_path):
    other = clone_as_partner(tmp_path)
    # wspólnik zdążył wypchnąć swoją sekcję, Daniel ma stary origin/main
    state.write_section(Paths(docs=other, code=None), "- wspólnik: testy rodziców")
    out = state.write_section(load_paths(), "- daniel: API")
    assert out["pushed"]
    secs = state.sections(git(kb, "show", "origin/main:STATE.md"))
    assert secs["W trakcie - Wspólnik"] == "- wspólnik: testy rodziców"
    assert secs["W trakcie - Daniel"] == "- daniel: API"


def test_handoff_parallel_both_succeed(kb, tmp_path):
    other = clone_as_partner(tmp_path)
    errors = []

    def go(paths, text):
        try:
            state.write_section(paths, text)
        except Exception as exc:  # zbieramy do asercji
            errors.append(exc)

    ts = [threading.Thread(target=go, args=(load_paths(), "- D")), threading.Thread(target=go, args=(Paths(docs=other, code=None), "- W"))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    run_git(kb, "fetch", "-q")
    secs = state.sections(git(kb, "show", "origin/main:STATE.md"))
    assert secs["W trakcie - Daniel"] == "- D" and secs["W trakcie - Wspólnik"] == "- W"


def test_current_focus_lists_needs_review(kb):
    p = kb / "kanon" / "cennik.md"
    p.write_text(set_field(p.read_text(encoding="utf-8"), "needs_review", "true"), encoding="utf-8")
    res, dt = call("get_current_focus", {})
    out = res.structured_content
    assert [d["path"] for d in out["needs_review"]] == ["kanon/cennik.md"]
    assert "Aktualny Cel" in out["sections"]
    assert dt < 4
