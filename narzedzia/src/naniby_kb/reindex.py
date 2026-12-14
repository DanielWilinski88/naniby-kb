"""Aktualizacja lokalnego indeksu qmd i znacznik „który commit jest w indeksie”.

Używane przez serwer MCP (automatycznie po pull/merge), doctor (FR-05.6)
oraz ręcznie: `uv run --project narzedzia naniby-kb-reindex`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from typing import Any

from .config import Paths, load_paths, qmd_env
from .gitutil import try_git

INDEXED_DIRS_FALLBACK = ("kanon", "robocze", "archiwum")


def indexed_dirs(paths: Paths) -> tuple[str, ...]:
    # Bez importu yaml, żeby doctor działał nawet bez zainstalowanych zależności.
    try:
        text = paths.qmd_config.read_text(encoding="utf-8")
    except FileNotFoundError:
        return INDEXED_DIRS_FALLBACK
    dirs = [line.split(":", 1)[1].strip().strip("\"'").removeprefix("./")
            for line in text.splitlines() if line.strip().startswith("path:")]
    return tuple(d for d in dirs if d) or INDEXED_DIRS_FALLBACK


def fingerprint(paths: Paths) -> str:
    h = hashlib.sha1()
    for d in indexed_dirs(paths):
        base = paths.docs / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            st = p.stat()
            h.update(f"{p.relative_to(paths.docs).as_posix()}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def read_stamp(paths: Paths) -> dict[str, Any] | None:
    try:
        return json.loads(paths.stamp.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def head_commit(paths: Paths) -> str | None:
    out = try_git(paths.docs, "rev-parse", "HEAD")
    return out.strip() if out else None


def state(paths: Paths) -> dict[str, Any]:
    stamp = read_stamp(paths)
    head = head_commit(paths)
    fp = fingerprint(paths)
    return {
        "stamp": stamp,
        "head": head,
        "fingerprint": fp,
        "stale": stamp is None or stamp.get("commit") != head or stamp.get("fingerprint") != fp,
        "embedded": bool(stamp and stamp.get("embedded")),
    }


def _qmd(paths: Paths, *args: str, timeout: float | None, log) -> None:
    exe = shutil.which("qmd")
    if exe is None:
        raise RuntimeError("nie znaleziono programu qmd (npm i -g @tobilu/qmd@2.9.0)")
    log(f"qmd {' '.join(args)}")
    res = subprocess.run([exe, *args], cwd=paths.docs, env=qmd_env(paths.docs), capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f"qmd {args[0]} zakończył się błędem: {(res.stderr or res.stdout).strip()[-800:]}")


def run(paths: Paths, *, embed: bool = True, log=print) -> dict[str, Any]:
    head = head_commit(paths)
    fp = fingerprint(paths)
    _qmd(paths, "update", timeout=600, log=log)
    if embed:
        # --timeout 0: bez limitu 30 min (pierwsze indeksowanie na CPU trwa godzinami).
        _qmd(paths, "embed", "--timeout", "0", timeout=None, log=log)
    stamp = {"commit": head, "fingerprint": fp, "embedded": embed, "at": dt.datetime.now().isoformat(timespec="seconds")}
    paths.stamp.parent.mkdir(parents=True, exist_ok=True)
    paths.stamp.write_text(json.dumps(stamp, indent=2), encoding="utf-8")
    return stamp


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aktualizuje lokalny indeks wyszukiwarki (qmd) bazy wiedzy.")
    ap.add_argument("--bez-embed", action="store_true", help="tylko indeks słów (BM25), bez wektorów")
    ap.add_argument("--jesli-trzeba", action="store_true", help="nic nie rób, gdy indeks jest aktualny")
    a = ap.parse_args(argv)
    paths = load_paths()
    if a.jesli_trzeba and not state(paths)["stale"]:
        print("Indeks jest aktualny.")
        return 0
    try:
        stamp = run(paths, embed=not a.bez_embed)
    except Exception as exc:  # komunikat dla człowieka zamiast stack trace
        print(f"[ERR] {exc}", file=sys.stderr)
        return 1
    print(f"Gotowe. Indeks odpowiada commitowi {str(stamp['commit'])[:9]}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
