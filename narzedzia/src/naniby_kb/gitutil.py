"""Cienka warstwa nad poleceniem git (bez zależności od bibliotek)."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


class GitError(RuntimeError):
    pass


def git(repo: Path, *args: str, timeout: float = 15, input_text: str | None = None, env: dict[str, str] | None = None) -> str:
    try:
        res = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            input=input_text,
            env=env,
        )
    except FileNotFoundError as exc:
        raise GitError("nie znaleziono programu git") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"git {args[0]}: przekroczony czas {timeout}s") from exc
    if res.returncode != 0:
        raise GitError(f"git {' '.join(args[:2])}: {res.stderr.strip() or res.stdout.strip()}")
    return res.stdout


def try_git(repo: Path, *args: str, timeout: float = 15) -> str | None:
    try:
        return git(repo, *args, timeout=timeout)
    except GitError:
        return None


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def ref_exists(repo: Path, ref: str) -> bool:
    return try_git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}") is not None


def user_identity(repo: Path) -> tuple[str, str]:
    name = (try_git(repo, "config", "user.name") or "").strip()
    email = (try_git(repo, "config", "user.email") or "").strip()
    return name, email


def show_files(repo: Path, ref: str, paths: list[str]) -> dict[str, str | None]:
    """Treść wielu plików z danego commita jednym wywołaniem (git cat-file --batch)."""
    if not paths:
        return {}
    req = "".join(f"{ref}:{p}\n" for p in paths)
    proc = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        input=req.encode("utf-8"),
        capture_output=True,
        timeout=15,
    )
    out = proc.stdout
    result: dict[str, str | None] = {}
    pos = 0
    for p in paths:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].decode("utf-8", "replace").split()
        pos = nl + 1
        if len(header) < 3 or header[1] == "missing":
            result[p] = None
            continue
        size = int(header[2])
        result[p] = out[pos : pos + size].decode("utf-8", "replace")
        pos += size + 1
    return result


def commit_file_on(repo: Path, parent: str, rel: str, content: str, message: str) -> str:
    """Nowy commit = parent + jeden plik, bez kopii roboczej i bez głównego indeksu gita.

    Tymczasowy indeks (GIT_INDEX_FILE) + commit-tree: otwarte pliki użytkownika,
    jego niezapisane zmiany i bieżąca gałąź zostają nietknięte.
    """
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
