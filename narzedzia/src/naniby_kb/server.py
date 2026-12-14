"""Serwer MCP bazy wiedzy Naniby (cienka nakładka na qmd, BRD v0.3 sekcja 5).

Uruchomienie (klient MCP): uv run --project <repo>/narzedzia naniby-kb-mcp
"""
from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import anyio
from mcp.server.mcpserver import Context, MCPServer

from . import changes, history, reindex
from .config import ALL_COLLECTIONS, DEFAULT_COLLECTIONS, Paths, load_paths
from .qmd import QmdBackend, read_document

REINDEX_EVERY_S = 60

INSTRUCTIONS = """Baza wiedzy Naniby (repo naniby-kb). Kolejność zaufania: kanon/ (status canonical) >
robocze/ (draft, unreviewed: oznaczaj jako niezatwierdzone) > archiwum/ (tylko historia).
- search: domyślne wyszukiwanie w kanon + robocze.
- get_document: pełna treść pliku.
- whats_new: co zmienił drugi założyciel (domyślnie 7 dni).
- check_historical_context: czy pomysł był już rozważany lub odrzucony (archiwum)."""


@dataclass
class AppState:
    paths: Paths
    qmd: QmdBackend


async def _keep_index_fresh(paths: Paths) -> None:
    """Po pull/merge nowy plik ma sam trafić do lokalnego indeksu (kryterium akceptacji v0.3)."""
    while True:
        try:
            if reindex.state(paths)["stale"]:
                await anyio.to_thread.run_sync(lambda: reindex.run(paths, log=lambda m: print(m, file=sys.stderr)))
        except Exception as exc:  # indeks to tło: błąd logujemy, narzędzia działają dalej
            print(f"naniby-kb: aktualizacja indeksu nie powiodła się: {exc}", file=sys.stderr)
        await anyio.sleep(REINDEX_EVERY_S)


@asynccontextmanager
async def lifespan(_server: MCPServer) -> AsyncIterator[AppState]:
    paths = load_paths()
    async with anyio.create_task_group() as tg:
        backend = QmdBackend(paths, tg)
        if os.environ.get("NANIBY_KB_AUTO_REINDEX", "1") != "0":
            tg.start_soon(_keep_index_fresh, paths)
        try:
            yield AppState(paths, backend)
        finally:
            backend.close()
            tg.cancel_scope.cancel()


mcp = MCPServer("naniby-kb", instructions=INSTRUCTIONS, lifespan=lifespan)


def _state(ctx: Context) -> AppState:
    return ctx.request_context.lifespan_context


def _check_collections(collections: list[str] | None, allowed: tuple[str, ...]) -> list[str]:
    cols = list(collections or DEFAULT_COLLECTIONS)
    bad = [c for c in cols if c not in allowed]
    if bad:
        raise ValueError(f"nieznane kolekcje: {bad}; dozwolone: {list(allowed)}")
    return cols


@mcp.tool()
async def search(
    query: str,
    ctx: Context,
    keywords: str | None = None,
    collections: list[str] | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Wyszukuje w bazie wiedzy (BM25 + wektory, bez rerankera).

    query: pytanie w języku naturalnym (PL lub EN).
    keywords: opcjonalne słowa kluczowe do wyszukiwania dokładnego (BM25); domyślnie z query.
    collections: domyślnie ["kanon", "robocze"]; "archiwum" tylko gdy użytkownik prosi o historię.
    """
    st = _state(ctx)
    cols = _check_collections(collections, ALL_COLLECTIONS)
    results = await st.qmd.query(query, keywords=keywords, collections=cols, limit=max(1, min(limit, 20)))
    return {"query": query, "collections": cols, "results": results}


@mcp.tool()
def get_document(path: str, ctx: Context) -> str:
    """Zwraca pełną treść dokumentu .md z repozytorium wiedzy (ścieżka względem repo, np. kanon/cennik.md)."""
    return read_document(_state(ctx).paths, path)


@mcp.tool()
def whats_new(
    ctx: Context,
    since_date: str | None = None,
    last_days: int | None = None,
    include_mine: bool = False,
) -> dict[str, Any]:
    """Briefing zmian w bazie wiedzy wprowadzonych przez drugiego założyciela.

    since_date: data RRRR-MM-DD; albo last_days (domyślnie 7 dni).
    include_mine: true, żeby pokazać też własne commity.
    Przed odczytem pobiera stan z GitHuba (git fetch); jeśli lokalna kopia jest w tyle, zwraca podpowiedź.
    Odpowiedz użytkownikowi zwięźle: kto, co, które dokumenty, co wymaga jego uwagi.
    """
    return changes.whats_new(_state(ctx).paths.docs, since_date=since_date, last_days=last_days, include_mine=include_mine)


@mcp.tool()
async def check_historical_context(idea: str, ctx: Context, keywords: str | None = None, limit: int = 5) -> dict[str, Any]:
    """Tryb Devil's Advocate: czy ten pomysł był już rozważany lub odrzucony.

    Przeszukuje wyłącznie archiwum/ oraz dokumenty ze statusem superseded/archive.
    Zwraca dokumenty z powodem (pole reason albo superseded_by).
    """
    return await history.check_historical_context(_state(ctx).qmd, idea, keywords, max(1, min(limit, 20)))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
