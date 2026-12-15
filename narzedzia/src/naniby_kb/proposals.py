"""propose_note (FR-04.4): propozycja dokumentu na gałęzi ai/*, bez dotykania kopii roboczej.

NFR-07: nic nie trafia na main. Commit powstaje poleceniami niskopoziomowymi gita
(tymczasowy indeks + commit-tree) na gałęzi ai/proposal-<temat>-<data>, więc pliki,
które użytkownik ma właśnie otwarte, i bieżąca gałąź zostają nietknięte.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import ALL_COLLECTIONS, MAIN_BRANCH, REMOTE, ROBOCZE
from .frontmatter import from_text, iter_documents
from .gitutil import GitError, git, ref_exists, try_git, user_identity
from .schema import ensure_qmd_block, validate_document

BRANCH_PREFIX = "ai/"
NEW_DOC_STATUSES = ("draft", "unreviewed")


class ProposalError(ValueError):
    pass


@dataclass
class Proposal:
    branch: str
    commit: str
    path: str
    is_new: bool
    pushed: bool
    push_problem: str | None
    compare_url: str | None
    pr_title: str
    pr_body: str
    warnings: list[str]

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def slugify(text: str, max_len: int = 40) -> str:
    t = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("Ł", "L"))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:max_len].rstrip("-") or "notatka"


def _check_path(repo: Path, path: str) -> str:
    rel = path.replace("\\", "/").lstrip("/")
    full = (repo / rel).resolve()
    if repo.resolve() not in full.parents or not rel.endswith(".md"):
        raise ProposalError("ścieżka musi wskazywać plik .md wewnątrz repozytorium wiedzy")
    if rel.split("/", 1)[0] not in ALL_COLLECTIONS:
        raise ProposalError(f"plik musi leżeć w jednym z katalogów: {', '.join(ALL_COLLECTIONS)}")
    if re.search(r"[^a-z0-9/._-]", rel):
        raise ProposalError("nazwa pliku: małe litery, cyfry i myślniki, bez spacji i polskich znaków")
    return rel


def github_compare_url(repo: Path, branch: str) -> str | None:
    url = (try_git(repo, "remote", "get-url", REMOTE) or "").strip()
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not m:
        return None
    return f"https://github.com/{m.group(1)}/{m.group(2)}/compare/{MAIN_BRANCH}...{branch}?expand=1"


def _unique_branch(repo: Path, base_name: str) -> str:
    name, n = base_name, 2
    while ref_exists(repo, f"refs/heads/{name}") or ref_exists(repo, f"refs/remotes/{REMOTE}/{name}"):
        name, n = f"{base_name}-{n}", n + 1
    return name


def _commit_file(repo: Path, parent: str, rel: str, content: str, message: str) -> str:
    """Nowy commit = parent + jeden plik, bez kopii roboczej i bez głównego indeksu."""
    fd, tmp_index = tempfile.mkstemp(prefix="naniby-kb-index-")
    os.close(fd)
    env = dict(os.environ, GIT_INDEX_FILE=tmp_index)
    try:
        git(repo, "read-tree", parent, env=env)
        blob = git(repo, "hash-object", "-w", "--stdin", "--path", rel, input_text=content).strip()
        git(repo, "update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", env=env)
        tree = git(repo, "write-tree", env=env).strip()
        return git(repo, "commit-tree", tree, "-p", parent, "-m", message).strip()
    finally:
        Path(tmp_index).unlink(missing_ok=True)


def _validate(repo: Path, rel: str, content: str, is_new: bool) -> tuple[str, list[str]]:
    content = ensure_qmd_block(content.replace("\r\n", "\n"))
    doc = from_text(rel, content)
    issues = validate_document(doc)
    errors = [i.message for i in issues if i.level == "error"]
    if is_new and rel.split("/", 1)[0] != ROBOCZE:
        errors.append("nowy dokument musi trafić do robocze/ (do kanonu przenosi tylko człowiek)")
    if is_new and doc.status not in NEW_DOC_STATUSES:
        errors.append(f"nowy dokument musi mieć status draft albo unreviewed (jest {doc.status!r})")
    if doc.meta.get("id"):
        clash = next((d.path for d in iter_documents(repo, ALL_COLLECTIONS) if d.id == doc.id and d.path != rel), None)
        if clash:
            errors.append(f"`id` {doc.id!r} jest już użyte w {clash}")
    if errors:
        raise ProposalError("nagłówek YAML nie przechodzi walidacji: " + "; ".join(errors))
    return content, [i.message for i in issues if i.level == "warning"]


def propose_note(
    repo: Path,
    *,
    path: str,
    content: str,
    topic: str,
    description: str,
    branch: str | None = None,
    push: bool = True,
    today: dt.date | None = None,
) -> Proposal:
    rel = _check_path(repo, path)
    try_git(repo, "fetch", "--quiet", REMOTE, MAIN_BRANCH, timeout=10)
    if branch:
        if not branch.startswith(BRANCH_PREFIX):
            raise ProposalError(f"gałąź musi zaczynać się od {BRANCH_PREFIX} (NFR-07)")
        if not ref_exists(repo, f"refs/heads/{branch}"):
            raise ProposalError(f"nie ma lokalnej gałęzi {branch}; pomiń parametr branch, żeby utworzyć nową")
        parent = git(repo, "rev-parse", f"refs/heads/{branch}").strip()
    else:
        base = f"{REMOTE}/{MAIN_BRANCH}" if ref_exists(repo, f"{REMOTE}/{MAIN_BRANCH}") else MAIN_BRANCH
        parent = git(repo, "rev-parse", base).strip()
        branch = _unique_branch(repo, f"{BRANCH_PREFIX}proposal-{slugify(topic)}-{(today or dt.date.today()).isoformat()}")

    is_new = try_git(repo, "cat-file", "-e", f"{parent}:{rel}") is None
    content, warnings = _validate(repo, rel, content, is_new)

    name, _email = user_identity(repo)
    message = f"{'Propozycja' if is_new else 'Zmiana'}: {topic}\n\n{description.strip()}\n\nProposed-by: AI (naniby-kb propose_note) dla {name or 'użytkownika'}"
    commit = _commit_file(repo, parent, rel, content, message)
    # update-ref z oczekiwaną starą wartością: nie nadpisze cudzej zmiany gałęzi
    old = parent if ref_exists(repo, f"refs/heads/{branch}") else ""
    git(repo, "update-ref", f"refs/heads/{branch}", commit, old)

    pushed, problem = False, None
    if push:
        try:
            git(repo, "push", "--quiet", REMOTE, f"refs/heads/{branch}:refs/heads/{branch}", timeout=30)
            pushed = True
        except GitError as exc:
            problem = f"{exc}. Gałąź jest lokalnie: w GitHub Desktop wybierz ją (Current branch) i kliknij Publish branch."

    pr_title = f"[AI] {topic}"
    pr_body = (
        f"{description.strip()}\n\n- Plik: `{rel}` ({'nowy' if is_new else 'zmiana'})\n"
        f"- Utworzone przez narzędzie propose_note na prośbę: {name or 'użytkownika'}\n\n"
        "Przeczytaj przed scaleniem. Do kanonu dokument przenosi człowiek (status canonical)."
    )
    return Proposal(branch, commit[:9], rel, is_new, pushed, problem, github_compare_url(repo, branch), pr_title, pr_body, warnings)
