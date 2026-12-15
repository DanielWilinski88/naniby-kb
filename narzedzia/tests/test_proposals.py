import pytest
from conftest import doc, run_git

from naniby_kb.gitutil import git
from naniby_kb.proposals import ProposalError, propose_note, slugify

DECISION = doc("cena-premium", "Decyzja: cena premium", "draft", "## Decyzja\n\nPremium 39 zł.", category="decision")


def test_slugify():
    assert slugify("Cena planu Premium — źdźbło łąki!") == "cena-planu-premium-zdzblo-laki"


def test_new_note_goes_to_ai_branch_without_touching_worktree(kb):
    (kb / "robocze" / "lokalna-zmiana.md").write_text("niezapisane", encoding="utf-8")  # praca w toku
    head_before = git(kb, "rev-parse", "HEAD").strip()
    p = propose_note(kb, path="robocze/decyzje/cena-premium.md", content=DECISION, topic="Cena premium", description="Ustalenie ceny.")
    assert p.branch.startswith("ai/proposal-cena-premium-") and p.is_new and p.pushed
    # main i kopia robocza nietknięte
    assert git(kb, "rev-parse", "HEAD").strip() == head_before
    assert git(kb, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert not (kb / "robocze" / "decyzje").exists()
    assert (kb / "robocze" / "lokalna-zmiana.md").read_text(encoding="utf-8") == "niezapisane"
    # na gałęzi jest plik, na zdalnym też
    assert "Premium 39 zł" in git(kb, "show", f"{p.branch}:robocze/decyzje/cena-premium.md")
    assert git(kb, "ls-remote", "origin", p.branch).strip()
    assert git(kb, "diff", "--name-only", f"main..{p.branch}").split() == ["robocze/decyzje/cena-premium.md"]
    assert "[AI]" in p.pr_title


def test_second_file_on_same_branch_and_unique_names(kb):
    p1 = propose_note(kb, path="robocze/decyzje/cena-premium.md", content=DECISION, topic="Cena premium", description="d")
    other = doc("plan-darmowy", "Plan darmowy", "draft", "3 historie.", category="decision")
    p2 = propose_note(kb, path="robocze/decyzje/plan-darmowy.md", content=other, topic="x", description="d", branch=p1.branch)
    assert p2.branch == p1.branch
    assert set(git(kb, "diff", "--name-only", f"main..{p1.branch}").split()) == {"robocze/decyzje/cena-premium.md", "robocze/decyzje/plan-darmowy.md"}
    p3 = propose_note(kb, path="robocze/decyzje/inna.md", content=doc("inna", "Inna", "draft", "x"), topic="Cena premium", description="d")
    assert p3.branch == p1.branch + "-2"


def test_edit_of_canon_allowed_on_branch(kb):
    edited = doc("cennik", "Cennik abonamentu", "canonical", "Abonament kosztuje 39 zł.", category="spec")
    p = propose_note(kb, path="kanon/cennik.md", content=edited, topic="Nowa cena", description="d")
    assert not p.is_new
    assert "29 zł" in (kb / "kanon" / "cennik.md").read_text(encoding="utf-8")  # kanon na dysku bez zmian


@pytest.mark.parametrize("path,content,msg", [
    ("kanon/nowy.md", doc("nowy", "Nowy", "canonical", "x"), "robocze/"),
    ("robocze/x.md", doc("x", "X", "canonical", "x"), "status"),
    ("robocze/x.md", "bez nagłówka", "YAML"),
    ("../poza.md", DECISION, "wewnątrz"),
    ("robocze/Zła Nazwa.md", DECISION, "małe litery"),
    ("robocze/cennik.md", doc("cennik", "Duplikat", "draft", "x"), "już użyte"),
])
def test_rejections(kb, path, content, msg):
    with pytest.raises(ProposalError, match=msg):
        propose_note(kb, path=path, content=content, topic="t", description="d")
    assert "ai/" not in git(kb, "branch", "--list")


def test_branch_must_be_ai(kb):
    with pytest.raises(ProposalError, match="ai/"):
        propose_note(kb, path="robocze/decyzje/x.md", content=DECISION, topic="t", description="d", branch="main")


def test_push_failure_keeps_local_branch(kb):
    run_git(kb, "remote", "set-url", "origin", str(kb / "nie-ma"))
    p = propose_note(kb, path="robocze/decyzje/cena-premium.md", content=DECISION, topic="t", description="d")
    assert not p.pushed and "Publish branch" in p.push_problem
    assert git(kb, "rev-parse", "--verify", p.branch).strip()


def test_qmd_block_is_filled(kb):
    text = DECISION.split("qmd:")[0] + "---\n# x\n"
    p = propose_note(kb, path="robocze/decyzje/cena-premium.md", content=text, topic="t", description="d")
    assert "    status: draft" in git(kb, "show", f"{p.branch}:robocze/decyzje/cena-premium.md")


def test_compare_url(kb):
    from naniby_kb.proposals import github_compare_url

    run_git(kb, "remote", "set-url", "origin", "git@github.com:DanielWilinski88/naniby-kb.git")
    assert github_compare_url(kb, "ai/x") == "https://github.com/DanielWilinski88/naniby-kb/compare/main...ai/x?expand=1"
