"""Pamięć robocza (BRD v0.4 FR-07): STATE.md, handoff, get_current_focus.

STATE.md ma stałe sekcje; handoff zmienia wyłącznie sekcję „W trakcie - <autor>”.
Zapis: commit samego STATE.md na origin/main (BRD v0.4 dopuszcza bezpośredni commit
do pliku stanu), zbudowany na świeżym origin/main i ponawiany przy wyścigu, co odpowiada
`git pull --rebase` z tabeli ryzyk. Kopia robocza użytkownika nie jest dotykana.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

import yaml

from .config import ALL_COLLECTIONS, MAIN_BRANCH, REMOTE, STATE_FILE, TEAM_FILE, Paths
from .frontmatter import iter_documents, set_field, summary
from .gitutil import GitError, commit_file_on, git, ref_exists, show_files, try_git, user_identity

GOAL = "Aktualny Cel"
WIP = "W trakcie - "
BLOCKERS = "Blokery i Decyzje"
PUSH_ATTEMPTS = 3
SEP = "\x1f"


class StateError(ValueError):
    pass


# --- kto jest kim --------------------------------------------------------------

def team(paths: Paths) -> list[dict[str, Any]]:
    f = paths.docs / TEAM_FILE
    data = yaml.safe_load(f.read_text(encoding="utf-8")) if f.is_file() else {}
    return list((data or {}).get("czlonkowie") or [])


def my_section(paths: Paths) -> str:
    name, email = user_identity(paths.docs)
    members = team(paths)
    for m in members:
        keys = [str(k).lower() for k in m.get("git") or []]
        if name.lower() in keys or (email and email.lower() in keys):
            return str(m["sekcja"])
    fallback = [m for m in members if not m.get("git")]
    if len(fallback) == 1:
        return str(fallback[0]["sekcja"])
    raise StateError(f"nie wiem, która sekcja STATE.md jest Twoja (git user.name={name!r}); dopisz się w {TEAM_FILE}")


# --- sekcje STATE.md ------------------------------------------------------------

_H2 = re.compile(r"^## (.+?)\s*$", re.M)


def sections(text: str) -> dict[str, str]:
    marks = list(_H2.finditer(text))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out[m.group(1)] = text[m.end():end].strip("\n")
    return out


def replace_section(text: str, heading: str, body: str) -> str:
    marks = list(_H2.finditer(text))
    for i, m in enumerate(marks):
        if m.group(1) == heading:
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            tail = "\n\n" if i + 1 < len(marks) else "\n"
            return text[: m.end()] + "\n\n" + body.strip() + tail + text[end:].lstrip("\n")
    raise StateError(f"w {STATE_FILE} brakuje sekcji „## {heading}”")


# --- commity do briefingu ---------------------------------------------------------

def my_commits(repo: Path, hours: int, identity: tuple[str, str]) -> list[dict[str, str]]:
    name, email = identity
    if not (name or email):
        return []
    out = try_git(repo, "log", "--all", f"--since={hours} hours ago", "--no-merges", f"--author={email or name}",
                  f"--format=%h{SEP}%aI{SEP}%D{SEP}%s{SEP}", "--shortstat") or ""
    commits: list[dict[str, str]] = []
    for line in out.split("\n"):
        if SEP in line:
            sha, date, refs, subject, _ = line.split(SEP, 4)
            commits.append({"sha": sha, "date": date, "refs": refs, "message": subject, "stat": ""})
        elif line.strip() and commits:
            commits[-1]["stat"] = line.strip()
    return commits


def handoff_context(paths: Paths, hours: int = 24) -> dict[str, Any]:
    section = my_section(paths)
    current = (paths.docs / STATE_FILE).read_text(encoding="utf-8") if (paths.docs / STATE_FILE).is_file() else ""
    me = user_identity(paths.docs)  # ta sama osoba w obu repo; repo kodu może nie mieć własnej konfiguracji
    return {
        "section": WIP + section,
        "current_section": sections(current).get(WIP + section, ""),
        "kb_commits": my_commits(paths.docs, hours, me),
        "code_commits": my_commits(paths.code, hours, me) if paths.code and paths.code.is_dir() else None,
        "hours": hours,
        "next_step": f"Napisz nową treść sekcji „{WIP}{section}” (lista: zrobione, w toku, następne) i wywołaj handoff z section_text.",
    }


# --- zapis ------------------------------------------------------------------------

def write_section(paths: Paths, body: str, *, push: bool = True, today: dt.date | None = None) -> dict[str, Any]:
    repo = paths.docs
    heading = WIP + my_section(paths)
    name, _ = user_identity(repo)
    last_error = ""
    for _attempt in range(PUSH_ATTEMPTS):
        try_git(repo, "fetch", "--quiet", REMOTE, MAIN_BRANCH, timeout=15)
        remote = f"{REMOTE}/{MAIN_BRANCH}"
        base = git(repo, "rev-parse", remote if ref_exists(repo, remote) else MAIN_BRANCH).strip()
        text = show_files(repo, base, [STATE_FILE]).get(STATE_FILE)
        if text is None:
            raise StateError(f"brak {STATE_FILE} na {MAIN_BRANCH}")
        new = replace_section(text, heading, body)
        new = set_field(new, "updated", f'"{(today or dt.date.today()).isoformat()}"')
        if new == text:
            return {"section": heading, "changed": False, "pushed": False}
        commit = commit_file_on(repo, base, STATE_FILE, new, f"handoff: {heading} ({name})")
        if not push:
            return {"section": heading, "changed": True, "pushed": False, "commit": commit[:9]}
        try:
            # Push tylko jako fast-forward z base: przy wyścigu z drugim założycielem ponawiamy na świeżym stanie.
            git(repo, "push", "--quiet", REMOTE, f"{commit}:refs/heads/{MAIN_BRANCH}", timeout=30)
        except GitError as exc:
            last_error = str(exc)
            continue
        _fast_forward_local(repo, base, commit)
        return {"section": heading, "changed": True, "pushed": True, "commit": commit[:9]}
    raise StateError(f"nie udało się zapisać {STATE_FILE} na GitHubie: {last_error}")


def _fast_forward_local(repo: Path, base: str, commit: str) -> None:
    """Jeśli lokalny main był na base i STATE.md nie ma lokalnych zmian, przesuń go (zwykły Pull)."""
    branch = (try_git(repo, "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    if branch != MAIN_BRANCH or (try_git(repo, "rev-parse", "HEAD") or "").strip() != base:
        return
    if (try_git(repo, "status", "--porcelain", "--", STATE_FILE) or "").strip():
        return
    try_git(repo, "merge", "--ff-only", "--quiet", commit)


# --- get_current_focus -----------------------------------------------------------

def current_focus(paths: Paths) -> dict[str, Any]:
    repo = paths.docs
    try_git(repo, "fetch", "--quiet", REMOTE, MAIN_BRANCH, timeout=2.5)
    remote = f"{REMOTE}/{MAIN_BRANCH}"
    ref = remote if ref_exists(repo, remote) else "HEAD"
    text = show_files(repo, ref, [STATE_FILE]).get(STATE_FILE) or ""
    flagged = [summary(d) for d in iter_documents(repo, ALL_COLLECTIONS) if d.meta.get("needs_review") is True]
    behind = try_git(repo, "rev-list", "--count", f"HEAD..{remote}") if ref == remote else None
    return {
        "source": f"{ref}:{STATE_FILE}",
        "state": text,
        "sections": sections(text),
        "needs_review": flagged,
        "local_behind_by": int(behind) if behind and behind.strip().isdigit() else None,
    }
