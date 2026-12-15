import datetime as dt

from conftest import DANIEL, WSPOLNIK, commit_file, doc, run_git

from naniby_kb import changes


def test_resolve_since():
    today = dt.date(2026, 12, 14)
    assert changes.resolve_since(None, None, today) == dt.date(2026, 12, 7)
    assert changes.resolve_since(None, 2, today) == dt.date(2026, 12, 12)
    assert changes.resolve_since("2026-12-01", 2, today) == dt.date(2026, 12, 1)


def test_whats_new_shows_only_partner(kb):
    out = changes.whats_new(kb, since_date="2026-12-01")
    assert out["ref"] == "origin/main"
    assert out["fetch_problem"] is None
    authors = {c["author"] for c in out["commits"]}
    assert authors == {WSPOLNIK[0]}
    paths = {d["path"] for d in out["documents"]}
    assert paths == {"robocze/onboarding.md", "robocze/stary-cennik.md"}
    onboarding = next(d for d in out["documents"] if d["path"] == "robocze/onboarding.md")
    assert onboarding["title"] == "Onboarding rodzica" and onboarding["status"] == "draft"
    assert onboarding["last_change"] == "dodany"


def test_whats_new_include_mine_and_since(kb):
    out = changes.whats_new(kb, since_date="2026-12-11", include_mine=True)
    assert {c["author"] for c in out["commits"]} == {DANIEL[0], WSPOLNIK[0]}
    assert all(c["date"] >= "2026-12-11" for c in out["commits"])


def test_whats_new_sees_partner_push_before_pull(kb, tmp_path):
    # Wspólnik pushuje z własnego klonu; u Daniela tylko fetch (jak w GitHub Desktop przed Pull).
    other = tmp_path / "wspolnik"
    run_git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    commit_file(other, "robocze/nowy.md", doc("nowy", "Nowy pomysł", "draft", "Treść."), "Nowy", author=WSPOLNIK)
    run_git(other, "push", "-q", "origin", "main")
    out = changes.whats_new(kb, last_days=30)
    assert "robocze/nowy.md" in {d["path"] for d in out["documents"]}
    assert out["local_behind_by"] == 1
    assert "Pull origin" in out["hint"]
