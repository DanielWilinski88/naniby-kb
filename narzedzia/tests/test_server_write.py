"""Etap 3.2 przez klienta MCP: propose_note, prompty, kolekcja kod."""
from conftest import doc, needs_model

from test_server import call, server

import anyio
from mcp.client.client import Client

from naniby_kb import reindex
from naniby_kb.config import load_paths
from naniby_kb.gitutil import git


def test_propose_note_tool(kb):
    content = doc("pomysl", "Pomysł", "draft", "Treść.")
    res, _ = call("propose_note", {"path": "robocze/pomysl.md", "content": content, "topic": "Pomysł", "description": "opis"})
    assert not res.is_error, res.content
    out = res.structured_content
    assert out["branch"].startswith("ai/proposal-pomysl-") and out["pushed"]
    assert git(kb, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"


def test_propose_note_tool_reports_validation_error(kb):
    res, _ = call("propose_note", {"path": "kanon/x.md", "content": doc("x", "X", "canonical", "x"), "topic": "t", "description": "d"})
    assert res.is_error and "robocze/" in res.content[0].text


def get_prompt(name, args):
    async def go():
        async with Client(server) as c:
            names = {p.name for p in (await c.list_prompts()).prompts}
            return names, await c.get_prompt(name, args)

    return anyio.run(go)


def test_prompts(kb):
    names, res = get_prompt("log_decision", {"topic": "cena premium"})
    assert {"log_decision", "check_code_impact"} <= names
    text = res.messages[0].content.text
    assert "propose_note" in text and "robocze/decyzje/" in text and 'author: "Daniel"' in text
    _, res = get_prompt("check_code_impact", {"change": "cena 39 zł"})
    assert "nie jest skonfigurowana" in res.messages[0].content.text


@needs_model
def test_code_collection_search(indexed_kb, code_repo):
    reindex.run(load_paths(), log=lambda _m: None)
    res, _ = call("search", {"query": "gdzie jest endpoint płatności za abonament", "keywords": "billing checkout", "collections": ["kod"]})
    assert not res.is_error, res.content
    top = res.structured_content["results"][0]
    assert top["repo"] == "kod" and top["path"] == "docs/specs/billing.md"
    res, _ = call("get_document", {"path": ".ai/decisions/ADR-0005-database-consolidation.md", "repo": "kod"})
    assert "subscriptions" in res.content[0].text
    _, pr = get_prompt("check_code_impact", {"change": "x"})
    assert "kolekcji `kod`" in pr.messages[0].content.text
