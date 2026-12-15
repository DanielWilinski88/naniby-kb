"""Delegacja wyszukiwania do qmd (BM25 + wektory) przez jego serwer MCP po stdio.

WHY: qmd 2.9 nie ma serwerowego wyłączenia rerankera, a reranker na CPU to ~60 s na
pytanie (pilot). Trzymamy jeden ciepły proces `qmd mcp` i zawsze wysyłamy rerank=false.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path
import sys
from contextlib import AsyncExitStack

from typing import Any

import anyio
import yaml
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from .config import Paths, qmd_env
from .frontmatter import from_text, summary


class SearchUnavailable(RuntimeError):
    pass


def collection_dirs(paths: Paths) -> dict[str, str]:
    """Kolekcja qmd -> katalog względem repo, z wersjonowanego .qmd/index.yml."""
    try:
        cfg = yaml.safe_load(paths.qmd_config.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return {}
    out: dict[str, str] = {}
    for name, c in (cfg.get("collections") or {}).items():
        p = str((c or {}).get("path") or name)
        out[name] = p[2:] if p.startswith("./") else p
    return out


_LEX_UNSAFE = re.compile(r'["\n\r]')


def lex_text(text: str) -> str:
    # lex w qmd ma składnię (cudzysłowy = fraza, -słowo = negacja); z pytania
    # w języku naturalnym robimy zwykłe słowa kluczowe.
    words = [w.lstrip("-") for w in _LEX_UNSAFE.sub(" ", text).split()]
    return " ".join(w for w in words if w)


class QmdBackend:
    """Leniwie uruchamiany, długo żyjący klient `qmd mcp`.

    Sesja klienta żyje we własnym zadaniu (anyio wymaga, żeby kontekst stdio był
    otwierany i zamykany w tym samym zadaniu); narzędzia tylko z niej korzystają.
    """

    def __init__(
        self,
        paths: Paths,
        task_group: anyio.abc.TaskGroup,
        *,
        index: str | None = None,
        base: Path | None = None,
        dirs: dict[str, str] | None = None,
        label: str | None = None,
    ) -> None:
        self.paths = paths
        self.index = index  # None = wersjonowany indeks repo wiedzy (.qmd/), inaczej nazwany indeks qmd
        self.base = base or paths.docs
        self.label = label
        self._tg = task_group
        self._lock = anyio.Lock()
        self._session: ClientSession | None = None
        self._ready: anyio.Event | None = None
        self._stop = anyio.Event()
        self._error: BaseException | None = None
        self.dirs = dirs if dirs is not None else collection_dirs(paths)

    async def _runner(self, ready: anyio.Event) -> None:
        try:
            exe = shutil.which("qmd")
            if exe is None:
                raise SearchUnavailable("nie znaleziono programu qmd (npm i -g @tobilu/qmd)")
            args = ["--index", self.index, "mcp"] if self.index else ["mcp"]
            params = StdioServerParameters(command=exe, args=args, cwd=str(self.base), env=qmd_env(self.base))
            async with AsyncExitStack() as stack:
                streams = await stack.enter_async_context(stdio_client(params, errlog=sys.stderr))
                session = await stack.enter_async_context(ClientSession(*streams))
                await session.initialize()
                self._session = session
                ready.set()
                await self._stop.wait()
        except Exception as exc:  # błąd trafia do wywołującego narzędzia
            self._error = exc
        finally:
            self._session = None
            ready.set()

    async def _get_session(self) -> ClientSession:
        async with self._lock:
            if self._session is None:
                self._error = None
                self._ready = anyio.Event()
                self._tg.start_soon(self._runner, self._ready)
                await self._ready.wait()
            if self._session is None:
                raise SearchUnavailable(f"wyszukiwarka qmd nie wystartowała: {self._error}")
            return self._session

    def close(self) -> None:
        self._stop.set()

    async def query(
        self,
        text: str,
        *,
        keywords: str | None = None,
        collections: list[str],
        limit: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        session = await self._get_session()
        searches = [{"type": "vec", "query": text}]
        lex = lex_text(keywords or text)
        if lex:
            searches.insert(0, {"type": "lex", "query": lex})
        args: dict[str, Any] = {"searches": searches, "collections": collections, "limit": limit, "rerank": False}
        if metadata_filter:
            args["filter"] = metadata_filter
        res = await session.call_tool("query", args)
        if res.is_error:
            msg = " ".join(getattr(c, "text", "") for c in res.content)
            raise SearchUnavailable(f"qmd query: {msg.strip()}")
        raw = (res.structured_content or {}).get("results", [])
        return [self._annotate(r) for r in raw]

    def to_repo_path(self, qmd_file: str) -> str:
        coll, _, rest = qmd_file.removeprefix("qmd://").partition("/")
        base = self.dirs.get(coll, coll)
        return f"{base}/{rest}" if base not in ("", ".") else rest

    def _annotate(self, r: dict[str, Any]) -> dict[str, Any]:
        rel = self.to_repo_path(str(r.get("file", "")))
        item: dict[str, Any] = {"path": rel, "score": round(float(r.get("score") or 0), 3)}
        if self.label:
            item["repo"] = self.label
        full = self.base / rel
        snippet = _clean_snippet(str(r.get("snippet") or ""))
        if full.is_file():
            # Status, tytuł, needs_review itd. czytamy z pliku, nie z qmd.metadata,
            # żeby odpowiedź pokazywała wszystkie pola nagłówka (qmd zna tylko blok qmd.metadata).
            text = full.read_text(encoding="utf-8")
            doc = from_text(rel, text)
            item.update(summary(doc))
            if int(r.get("line") or 0) <= _front_matter_lines(text):
                # Trafienie w nagłówek (tytuł/summary) nic nie mówi modelowi: dajemy początek treści.
                snippet = _body_excerpt(doc.body)
        else:
            item["title"] = r.get("title")
        item["snippet"] = snippet
        return item


_SNIPPET_HEADER = re.compile(r"^\d+: @@.*$", re.M)
_LINE_NO = re.compile(r"^\d+: ", re.M)


def _front_matter_lines(text: str) -> int:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return 0
    for i, ln in enumerate(lines[1:], start=2):
        if ln.strip() == "---":
            return i
    return 0


def _body_excerpt(body: str, limit: int = 400) -> str:
    text = " ".join(ln.strip() for ln in body.strip().splitlines() if ln.strip() and not ln.startswith("# "))
    return text[:limit] + ("…" if len(text) > limit else "")


def _clean_snippet(s: str) -> str:
    s = _SNIPPET_HEADER.sub("", s)
    s = _LINE_NO.sub("", s)
    return s.strip()


def read_document(paths: Paths, rel: str) -> str:
    """Bezpieczny odczyt pliku .md z repo wiedzy (bez wychodzenia poza repo)."""
    full = (paths.docs / rel).resolve()
    if paths.docs not in full.parents or full.suffix.lower() != ".md":
        raise ValueError("dozwolone są tylko pliki .md wewnątrz repozytorium wiedzy")
    if not full.is_file():
        raise FileNotFoundError(rel)
    return full.read_text(encoding="utf-8")


__all__ = ["QmdBackend", "SearchUnavailable", "read_document", "collection_dirs", "lex_text"]
