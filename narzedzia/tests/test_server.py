"""Serwer MCP end-to-end: klient MCP w procesie, prawdziwy qmd i model (gdy dostępne)."""
from __future__ import annotations

import sys
import time

import anyio
import pytest
from conftest import needs_model, needs_qmd
from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters

from naniby_kb.server import mcp as server


def call(name: str, args: dict, target=server):
    async def go():
        async with Client(target) as c:
            t0 = time.perf_counter()
            res = await c.call_tool(name, args)
            return res, time.perf_counter() - t0

    return anyio.run(go)


def test_tools_listed():
    async def go():
        async with Client(server) as c:
            return {t.name for t in (await c.list_tools()).tools}

    assert {"search", "get_document", "whats_new", "check_historical_context"} <= anyio.run(go)


def test_get_document_blocks_escape(kb):
    res, _ = call("get_document", {"path": "kanon/cennik.md"})
    assert "29 zł" in res.content[0].text
    res, _ = call("get_document", {"path": "../origin.git/config"})
    assert res.is_error


def test_whats_new_tool(kb):
    res, dt = call("whats_new", {"last_days": 30})
    assert not res.is_error
    assert {d["path"] for d in res.structured_content["documents"]} == {"robocze/onboarding.md", "robocze/stary-cennik.md"}
    assert dt < 4  # NFR-02b


@needs_model
def test_search_default_excludes_archive(indexed_kb):
    res, _ = call("search", {"query": "reklamy między historiami"})
    assert not res.is_error, res.content
    paths = [r["path"] for r in res.structured_content["results"]]
    assert "archiwum/reklamy.md" not in paths
    res, dt = call("search", {"query": "ile kosztuje abonament miesięcznie?", "keywords": "abonament cena"})
    top = res.structured_content["results"][0]
    assert top["path"] == "kanon/cennik.md" and top["status"] == "canonical"
    assert "29 zł" in top["snippet"]


@needs_model
def test_historical_context_returns_reason(indexed_kb):
    res, dt = call("check_historical_context", {"idea": "Czy możemy pokazywać reklamy w aplikacji?"})
    assert not res.is_error, res.content
    results = res.structured_content["results"]
    top = results[0]
    assert top["path"] == "archiwum/reklamy.md"
    assert "zaufanie rodziców" in top["why_historical"]
    # superseded poza archiwum też się liczy, kanon nie
    res, _ = call("check_historical_context", {"idea": "abonament 19 zł bez limitu"})
    paths = [r["path"] for r in res.structured_content["results"]]
    assert "robocze/stary-cennik.md" in paths
    assert not any(p.startswith("kanon/") for p in paths)
    print(f"check_historical_context: {dt:.2f}s (z zimnym startem qmd)")


@needs_qmd
def test_stdio_server_starts(kb):
    params = StdioServerParameters(command=sys.executable, args=["-m", "naniby_kb.server"], env={"DOCS_REPO_PATH": str(kb), "NANIBY_KB_AUTO_REINDEX": "0"})
    res, _ = call("whats_new", {"last_days": 30}, target=params)
    assert not res.is_error


@needs_model
def test_state_is_searchable_by_default(indexed_kb):
    res, _ = call("search", {"query": "jaki jest aktualny cel i kto co robi", "keywords": "cel trakcie"})
    paths = [r["path"] for r in res.structured_content["results"]]
    assert "STATE.md" in paths, paths
