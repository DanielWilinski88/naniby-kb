"""Wspólne fikstury: tymczasowe repo wiedzy z historią dwóch autorów."""
from __future__ import annotations

import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# Model do testów wyszukiwania wektorowego: lokalny plik GGUF (np. Qwen3-Embedding-0.6B-Q8_0).
TEST_MODEL = os.environ.get("NANIBY_KB_TEST_EMBED_MODEL", "")

DANIEL = ("Daniel", "daniel@example.com")
WSPOLNIK = ("Wspolnik", "wspolnik@example.com")


def doc(id_: str, title: str, status: str, body: str, category: str = "note", **extra: object) -> str:
    lines = [
        "---",
        f'id: "{id_}"',
        f'title: "{title}"',
        'created: "2026-12-01"',
        f'updated: "{extra.pop("updated", "2026-12-01")}"',
        'author: "test"',
        f"category: {category}",
        f'summary: "{title}."',
        f"status: {status}",
    ]
    for k, v in extra.items():
        lines.append(f"{k}: {v}")
    lines += ["qmd:", "  metadata:", f"    status: {status}", f"    category: {category}", "---", "", f"# {title}", "", textwrap.dedent(body).strip(), ""]
    return "\n".join(lines)


def run_git(repo: Path, *args: str, author: tuple[str, str] = DANIEL, date: str | None = None) -> str:
    env = dict(os.environ)
    env.update({"GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1], "GIT_COMMITTER_NAME": author[0], "GIT_COMMITTER_EMAIL": author[1]})
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout


def commit_file(repo: Path, rel: str, text: str, msg: str, author: tuple[str, str] = DANIEL, date: str | None = None) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    run_git(repo, "add", rel)
    run_git(repo, "commit", "-q", "-m", msg, author=author, date=date)


@pytest.fixture
def kb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Repo wiedzy z origin (bare), dokumentami i commitami obu założycieli."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    repo = tmp_path / "kb"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    run_git(repo, "config", "user.name", DANIEL[0])
    run_git(repo, "config", "user.email", DANIEL[1])
    run_git(repo, "remote", "add", "origin", str(origin))
    (repo / ".qmd").mkdir()
    cfg = (ROOT / ".qmd" / "index.yml").read_text(encoding="utf-8")
    if TEST_MODEL:
        cfg = cfg.replace("hf:Qwen/Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf", TEST_MODEL)
    (repo / ".qmd" / "index.yml").write_text(cfg, encoding="utf-8")
    shutil.copyfile(ROOT / ".qmd" / "kod.yml", repo / ".qmd" / "kod.yml")
    for f in ("STATE.md", "zespol.yml"):
        if (ROOT / f).is_file():
            shutil.copyfile(ROOT / f, repo / f)
    (repo / ".gitignore").write_text(".qmd/*\n!.qmd/index.yml\n", encoding="utf-8")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-q", "-m", "init", date="2026-11-01T10:00:00")
    commit_file(repo, "kanon/cennik.md", doc("cennik", "Cennik abonamentu", "canonical",
                "Abonament kosztuje 29 zł miesięcznie. Darmowy plan: 3 historie dziennie.", category="spec"),
                "Cennik", date="2026-12-10T10:00:00")
    commit_file(repo, "kanon/architektura-auth.md", doc("architektura-auth", "Architektura logowania", "canonical",
                "Rodzic loguje się przez link e-mail (magic link). Dziecko nie ma konta.", category="spec"),
                "Auth", date="2026-12-10T11:00:00")
    commit_file(repo, "archiwum/reklamy.md", doc("reklamy-w-aplikacji", "Reklamy w aplikacji", "archive",
                "Rozważaliśmy reklamy między historiami. Odrzucone.", category="decision",
                reason='"Reklamy dla dzieci łamią zaufanie rodziców i wymogi sklepów."'),
                "Archiwum: reklamy", date="2026-12-11T09:00:00")
    commit_file(repo, "robocze/onboarding.md", doc("onboarding-rodzica", "Onboarding rodzica", "draft",
                "Pierwsze uruchomienie: rodzic wybiera wiek dziecka i ulubione tematy."),
                "Onboarding szkic", author=WSPOLNIK, date="2026-12-12T18:00:00")
    commit_file(repo, "robocze/stary-cennik.md", doc("stary-cennik", "Stary cennik 19 zł", "superseded",
                "Abonament 19 zł miesięcznie bez limitu historii.", category="spec", superseded_by='"cennik"'),
                "Stary cennik", author=WSPOLNIK, date="2026-12-13T08:00:00")
    run_git(repo, "push", "-q", "origin", "main")
    monkeypatch.setenv("DOCS_REPO_PATH", str(repo))
    monkeypatch.setenv("NANIBY_KB_AUTO_REINDEX", "0")
    return repo


def have_qmd() -> bool:
    return shutil.which("qmd") is not None


needs_qmd = pytest.mark.skipif(not have_qmd(), reason="brak qmd")
needs_model = pytest.mark.skipif(not (have_qmd() and TEST_MODEL and Path(TEST_MODEL).is_file()), reason="brak qmd albo modelu (NANIBY_KB_TEST_EMBED_MODEL)")


@pytest.fixture
def indexed_kb(kb: Path) -> Path:
    from naniby_kb import reindex
    from naniby_kb.config import load_paths

    os.environ.setdefault("QMD_FORCE_CPU", "1")
    reindex.run(load_paths(), embed=True, log=lambda _m: None)
    return kb


@pytest.fixture(autouse=True)
def _no_background_reindex(monkeypatch: pytest.MonkeyPatch) -> None:
    # Testy nie mogą indeksować prawdziwego repo (serwer bez DOCS_REPO_PATH widzi katalog nad narzedzia/).
    monkeypatch.setenv("NANIBY_KB_AUTO_REINDEX", "0")


@pytest.fixture
def code_repo(kb: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Minimalne repo kodu (jak yoomi): ADR-y w .ai/decisions, specyfikacje w docs/."""
    code = tmp_path / "yoomi"
    subprocess.run(["git", "init", "-q", "-b", "main", str(code)], check=True)
    commit_file(code, ".ai/decisions/ADR-0005-database-consolidation.md",
                "# ADR-0005: Konsolidacja baz\n\nJedna baza Postgres dla API; tabela subscriptions trzyma plan i cenę.\n", "adr")
    commit_file(code, "docs/specs/billing.md", "# Billing\n\nEndpoint POST /api/billing/checkout tworzy płatność za abonament.\n", "spec")
    commit_file(code, "apps/api/src/billing.ts", "export const PRICE = 29;\n", "code")
    monkeypatch.setenv("CODE_REPO_PATH", str(code))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))
    return code
