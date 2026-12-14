"""whats_new (FR-04.5): briefing zmian wprowadzonych przez drugiego założyciela."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from .config import MAIN_BRANCH, REMOTE
from .frontmatter import from_text, summary
from .gitutil import GitError, git, ref_exists, show_files, try_git, user_identity

SEP = "\x1f"
MAX_FILES = 60


def resolve_since(since_date: str | None, last_days: int | None, today: dt.date | None = None) -> dt.date:
    today = today or dt.date.today()
    if since_date:
        return dt.date.fromisoformat(since_date)
    return today - dt.timedelta(days=last_days if last_days is not None else 7)


def fetch(repo: Path, timeout: float = 2.5) -> str | None:
    """Pobiera origin (krótko, NFR-02b). Zwraca opis problemu albo None."""
    try:
        git(repo, "fetch", "--quiet", REMOTE, MAIN_BRANCH, timeout=timeout)
        return None
    except GitError as exc:
        return str(exc)


def _parse_log(out: str) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in out.split("\n"):  # nie splitlines(): traktuje \x1e jako koniec linii
        if line.startswith("\x1e"):
            sha, name, email, date, subject = line[1:].split(SEP, 4)
            cur = {"sha": sha[:9], "author": name, "email": email, "date": date, "message": subject, "files": []}
            commits.append(cur)
        elif line.strip() and cur is not None:
            parts = line.split("\t")
            status, path = parts[0], parts[-1]
            cur["files"].append({"change": _CHANGE.get(status[0], status), "path": path})
    return commits


_CHANGE = {"A": "dodany", "M": "zmieniony", "D": "usunięty", "R": "przeniesiony", "C": "skopiowany", "T": "zmieniony"}


def whats_new(
    repo: Path,
    *,
    since_date: str | None = None,
    last_days: int | None = None,
    include_mine: bool = False,
    do_fetch: bool = True,
) -> dict[str, Any]:
    since = resolve_since(since_date, last_days)
    fetch_problem = fetch(repo) if do_fetch else "pominięto"
    remote_ref = f"{REMOTE}/{MAIN_BRANCH}"
    ref = remote_ref if ref_exists(repo, remote_ref) else "HEAD"
    my_name, my_email = user_identity(repo)

    out = git(
        repo, "log", ref, f"--since={since.isoformat()} 00:00", "--no-merges", "--name-status",
        f"--format=\x1e%H{SEP}%an{SEP}%ae{SEP}%aI{SEP}%s",
    )
    commits = _parse_log(out)
    if not include_mine and (my_email or my_name):
        commits = [c for c in commits if not _is_me(c, my_name, my_email)]

    files = _files_overview(repo, ref, commits)
    behind = None
    if ref == remote_ref:
        cnt = try_git(repo, "rev-list", "--count", f"HEAD..{remote_ref}")
        behind = int(cnt.strip()) if cnt else None

    return {
        "since": since.isoformat(),
        "ref": ref,
        "me": {"name": my_name, "email": my_email},
        "fetch_problem": fetch_problem,
        "local_behind_by": behind,
        "hint": _hint(behind, fetch_problem),
        "commit_count": len(commits),
        "commits": [{k: v for k, v in c.items() if k != "files"} | {"files": [f["path"] for f in c["files"]]} for c in commits],
        "documents": files,
    }


def _is_me(c: dict[str, Any], name: str, email: str) -> bool:
    return bool((email and c["email"].lower() == email.lower()) or (name and c["author"] == name))


def _files_overview(repo: Path, ref: str, commits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_path: dict[str, dict[str, Any]] = {}
    for c in commits:  # od najnowszego
        for f in c["files"]:
            entry = by_path.setdefault(
                f["path"], {"path": f["path"], "last_change": f["change"], "last_date": c["date"], "authors": [], "commits": 0}
            )
            entry["commits"] += 1
            if c["author"] not in entry["authors"]:
                entry["authors"].append(c["author"])
    paths = list(by_path)[:MAX_FILES]
    md = [p for p in paths if p.endswith(".md")]
    contents = show_files(repo, ref, md)
    result = []
    for p in paths:
        entry = by_path[p]
        text = contents.get(p)
        if text is not None:
            s = summary(from_text(p, text))
            s.pop("path", None)
            entry.update(s)
        result.append(entry)
    return result


def _hint(behind: int | None, fetch_problem: str | None) -> str:
    parts = []
    if behind:
        parts.append(f"Lokalna kopia jest {behind} commit(ów) za GitHubem: w GitHub Desktop kliknij Fetch origin, potem Pull origin.")
    if fetch_problem and fetch_problem != "pominięto":
        parts.append("Nie udało się pobrać zmian z GitHuba, raport może nie zawierać najnowszych commitów.")
    return " ".join(parts) or "Lokalna kopia jest aktualna."
