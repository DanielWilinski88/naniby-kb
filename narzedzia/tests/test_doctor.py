import json

from conftest import commit_file, doc, run_git, WSPOLNIK

from naniby_kb import doctor, setup
from naniby_kb.config import load_paths


def levels(rep):
    return {r.name: r.level for r in rep.results}


def test_git_checks_up_to_date(kb):
    rep = doctor.run_checks(load_paths(), [doctor.check_git])
    assert levels(rep)["Zgodność z GitHub"] == "OK"
    assert levels(rep)["Gałąź"] == "OK"


def test_git_checks_behind(kb, tmp_path):
    other = tmp_path / "w"
    run_git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    commit_file(other, "robocze/x.md", doc("x", "X", "draft", "x"), "x", author=WSPOLNIK)
    run_git(other, "push", "-q", "origin", "main")
    rep = doctor.run_checks(load_paths(), [doctor.check_git])
    r = next(x for x in rep.results if x.name == "Zgodność z GitHub")
    assert r.level == "WARN" and "Pull origin" in r.fix


def test_index_missing_then_stale(kb):
    p = load_paths()
    rep = doctor.run_checks(p, [doctor.check_index])
    assert levels(rep)["Indeks"] == "ERR"
    p.qmd_index.write_bytes(b"")
    p.stamp.write_text(json.dumps({"commit": "deadbeef", "fingerprint": "x", "at": "wczoraj"}), encoding="utf-8")
    rep = doctor.run_checks(p, [doctor.check_index])
    assert levels(rep)["Indeks a commit"] == "WARN"


def test_mcp_handshake(kb):
    ok, detail = doctor._mcp_handshake()
    assert ok, detail
    assert "whats_new" in detail


def test_failing_check_does_not_stop_report(kb):
    def boom(_r, _p):
        raise RuntimeError("x")

    rep = doctor.run_checks(load_paths(), [boom, doctor.check_python])
    assert rep.results[0].level == "ERR" and len(rep.results) >= 2
    assert rep.worst == "ERR"


def test_register_claude_desktop_keeps_other_servers(kb, tmp_path):
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"mcpServers": {"inny": {"command": "x"}, "naniby-kb": {"env": {"CODE_REPO_PATH": "/kod"}}}}), encoding="utf-8")
    assert setup.register_claude_desktop(cfg, kb) == "zaktualizowano"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["mcpServers"]["inny"] == {"command": "x"}
    entry = data["mcpServers"]["naniby-kb"]
    assert entry["args"][-1] == "naniby-kb-mcp"
    assert entry["env"] == {"CODE_REPO_PATH": "/kod", "DOCS_REPO_PATH": str(kb)}
    assert cfg.with_suffix(".json.bak").is_file()
    # klient widzi wpis
    rep = doctor.Report()
    doctor.claude_desktop_config = lambda: cfg  # type: ignore[assignment]
    doctor.check_client(rep, load_paths())
    assert rep.results[0].level == "OK"
