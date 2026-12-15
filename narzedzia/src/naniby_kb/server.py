"""Serwer MCP bazy wiedzy Naniby (cienka nakładka na qmd, BRD v0.3 sekcja 5).

Uruchomienie (klient MCP): uv run --project <repo>/narzedzia naniby-kb-mcp
"""
from __future__ import annotations

import functools
import inspect
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import anyio
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import changes, code_docs, devcontext, history, prompts, reindex, state
from .config import DEFAULT_COLLECTIONS, FEEDBACK, METRICS, SEARCH_COLLECTIONS, Paths, load_paths
from .gitutil import GitError, user_identity
from .proposals import ProposalError
from .proposals import propose_note as _propose_note
from .qmd import QmdBackend, SearchUnavailable, read_document

REINDEX_EVERY_S = 60

INSTRUCTIONS = """Baza wiedzy Naniby (repo naniby-kb). Kolejność zaufania: kanon/ (status canonical) >
robocze/ (draft, unreviewed: oznaczaj jako niezatwierdzone) > archiwum/ (tylko historia).
- search: domyślne wyszukiwanie w kanon + robocze.
- get_document: pełna treść pliku.
- whats_new: co zmienił drugi założyciel (domyślnie 7 dni).
- check_historical_context: czy pomysł był już rozważany lub odrzucony (archiwum).
- propose_note: zapis propozycji na gałęzi ai/* do przeglądu w PR (nigdy na main).
- kolekcja "kod" w search: dokumentacja techniczna repo kodu (yoomi), jeśli skonfigurowana.
- get_current_focus: wywołaj na starcie rozmowy o pracy nad Naniby (STATE.md + dokumenty do przeglądu).
- handoff: podsumowanie dnia do STATE.md (tylko własna sekcja autora).
- prepare_dev_context: brief implementacyjny (kanon + repo kodu + archiwum + pliki) przed kodowaniem funkcji.
- kolekcja "metrics" w search: zanonimizowane agregaty z produkcji (tylko na żądanie).
Prompty: log_decision, check_code_impact, handoff, audit_architecture_and_cost, audit_security_and_privacy,
challenge_product_hypothesis."""


@dataclass
class AppState:
    paths: Paths
    qmd: QmdBackend
    code: QmdBackend | None


async def _keep_index_fresh(paths: Paths) -> None:
    """Po pull/merge nowy plik ma sam trafić do lokalnego indeksu (kryterium akceptacji v0.3)."""
    while True:
        try:
            st = reindex.state(paths)
            if st["stale"] or st["code_stale"]:
                await anyio.to_thread.run_sync(lambda: reindex.run(paths, log=lambda m: print(m, file=sys.stderr)))
        except Exception as exc:  # indeks to tło: błąd logujemy, narzędzia działają dalej
            print(f"naniby-kb: aktualizacja indeksu nie powiodła się: {exc}", file=sys.stderr)
        await anyio.sleep(REINDEX_EVERY_S)


@asynccontextmanager
async def lifespan(_server: MCPServer) -> AsyncIterator[AppState]:
    paths = load_paths()
    async with anyio.create_task_group() as tg:
        backend = QmdBackend(paths, tg)
        code = None
        if paths.code is not None:
            code = QmdBackend(paths, tg, index=code_docs.CODE_INDEX, base=paths.code,
                              dirs=code_docs.collection_dirs(paths), label=code_docs.CODE)
        if os.environ.get("NANIBY_KB_AUTO_REINDEX", "1") != "0":
            tg.start_soon(_keep_index_fresh, paths)
        try:
            yield AppState(paths, backend, code)
        finally:
            backend.close()
            if code is not None:
                code.close()
            tg.cancel_scope.cancel()


mcp = MCPServer("naniby-kb", instructions=INSTRUCTIONS, lifespan=lifespan)


# Błędy, których treść ma zobaczyć użytkownik/model (inne SDK maskuje jako „Error executing tool”).
USER_ERRORS = (ProposalError, state.StateError, SearchUnavailable, GitError, ValueError, FileNotFoundError)


def user_errors(fn):
    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def wrapper(*a, **kw):
            try:
                return await fn(*a, **kw)
            except USER_ERRORS as exc:
                raise ToolError(_msg(exc)) from exc
    else:
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            try:
                return fn(*a, **kw)
            except USER_ERRORS as exc:
                raise ToolError(_msg(exc)) from exc
    return wrapper


def _msg(exc: Exception) -> str:
    return f"nie znaleziono pliku: {exc}" if isinstance(exc, FileNotFoundError) else str(exc)


def _state(ctx: Context) -> AppState:
    return ctx.request_context.lifespan_context


def _check_collections(collections: list[str] | None, allowed: tuple[str, ...]) -> list[str]:
    cols = list(collections or DEFAULT_COLLECTIONS)
    bad = [c for c in cols if c not in allowed]
    if bad:
        raise ValueError(f"nieznane kolekcje: {bad}; dozwolone: {list(allowed)}")
    return cols


@mcp.tool()
@user_errors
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
    collections: domyślnie ["stan", "kanon", "robocze"] (stan = STATE.md); "archiwum" tylko gdy użytkownik prosi o historię;
      "kod" = dokumentacja techniczna repo kodu (ADR-y, specyfikacje), jeśli skonfigurowana.
    """
    st = _state(ctx)
    allowed = SEARCH_COLLECTIONS + ((code_docs.CODE,) if st.code else ())
    cols = _check_collections(collections, allowed)
    limit = max(1, min(limit, 20))
    results: list[dict[str, Any]] = []
    kb_cols = [c for c in cols if c != code_docs.CODE]
    if kb_cols:
        results += await st.qmd.query(query, keywords=keywords, collections=kb_cols, limit=limit)
    if st.code and code_docs.CODE in cols:
        results += await st.code.query(query, keywords=keywords, collections=list(st.code.dirs), limit=limit)
        results.sort(key=lambda r: -r["score"])
    return {"query": query, "collections": cols, "results": results[:limit]}


@mcp.tool()
@user_errors
def get_document(path: str, ctx: Context, repo: str = "kb") -> str:
    """Zwraca pełną treść dokumentu .md (ścieżka względem repo, np. kanon/cennik.md).

    repo: "kb" (repo wiedzy, domyślnie) albo "kod" (repo kodu, tylko odczyt; ścieżki z wyników search).
    """
    st = _state(ctx)
    if repo == code_docs.CODE:
        if st.paths.code is None:
            raise ValueError("repo kodu nie jest skonfigurowane (CODE_REPO_PATH)")
        return read_document(Paths(docs=st.paths.code, code=None), path)
    return read_document(st.paths, path)


@mcp.tool()
@user_errors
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
@user_errors
async def check_historical_context(idea: str, ctx: Context, keywords: str | None = None, limit: int = 5) -> dict[str, Any]:
    """Tryb Devil's Advocate: czy ten pomysł był już rozważany lub odrzucony.

    Przeszukuje wyłącznie archiwum/ oraz dokumenty ze statusem superseded/archive.
    Zwraca dokumenty z powodem (pole reason albo superseded_by).
    """
    return await history.check_historical_context(_state(ctx).qmd, idea, keywords, max(1, min(limit, 20)))


@mcp.tool()
@user_errors
def propose_note(path: str, content: str, topic: str, description: str, ctx: Context, branch: str | None = None) -> dict[str, Any]:
    """Zapisuje propozycję dokumentu (nowego albo zmiany istniejącego) na gałęzi ai/proposal-<temat>-<data>.

    Nigdy nie zapisuje na main ani w kopii roboczej użytkownika; scalenie robi człowiek przez PR (NFR-07).
    path: np. robocze/decyzje/cena-premium.md (nowe dokumenty tylko w robocze/, status draft).
    content: cały plik z nagłówkiem YAML (id = nazwa pliku; blok qmd.metadata uzupełni się sam).
    topic: krótki temat do nazwy gałęzi. description: opis do PR.
    branch: podaj gałąź ai/... z poprzedniego wywołania, żeby dołożyć kolejny plik do tej samej propozycji.
    Zwraca gałąź, compare_url do otwarcia PR oraz gotowy tytuł i opis PR.
    """
    st = _state(ctx)
    return _propose_note(st.paths.docs, path=path, content=content, topic=topic, description=description, branch=branch).as_dict()


@mcp.tool()
@user_errors
async def prepare_dev_context(feature_topic: str, ctx: Context, keywords: str | None = None) -> dict[str, Any]:
    """Implementation Brief dla agenta kodującego (Claude Code / Cursor) przed implementacją funkcji.

    Łączy: wymagania z kanonu (najtrafniejsze sekcje), ADR-y i specyfikacje z repo kodu,
    ostrzeżenia z archiwum i listę plików kodu (code_refs + pliki wspomniane w ADR-ach).
    Maks. ok. 4000 tokenów. Przekaż pole `brief` agentowi jako kontekst zadania.
    keywords: opcjonalne słowa kluczowe (także angielskie nazwy z kodu).
    """
    st = _state(ctx)
    return await devcontext.prepare_dev_context(st.paths, st.qmd, st.code, feature_topic, keywords)


@mcp.tool()
@user_errors
def get_current_focus(ctx: Context) -> dict[str, Any]:
    """Bieżący kontekst operacyjny: STATE.md z GitHuba (cel, kto co robi, blokery) i dokumenty z needs_review: true.

    Wywołaj na początku rozmowy o pracy nad Naniby, żeby osadzić odpowiedzi w aktualnym stanie.
    """
    return state.current_focus(_state(ctx).paths)


@mcp.tool()
@user_errors
def handoff(ctx: Context, section_text: str | None = None, hours: int = 24) -> dict[str, Any]:
    """Przekazanie pałeczki: aktualizuje w STATE.md wyłącznie sekcję „W trakcie - <ja>”.

    Bez section_text: zwraca moje commity z ostatnich `hours` godzin (repo wiedzy i repo kodu)
    oraz obecną treść mojej sekcji, żebyś napisał nową.
    Z section_text: zapisuje sekcję (commit samego STATE.md na main, ponawiany przy wyścigu).
    Pokaż użytkownikowi treść przed zapisem.
    """
    paths = _state(ctx).paths
    if section_text is None:
        return state.handoff_context(paths, max(1, min(hours, 24 * 7)))
    return state.write_section(paths, section_text)


@mcp.prompt(name="handoff")
def handoff_prompt(ctx: Context) -> str:
    """Koniec dnia: podsumuj moją pracę z ostatnich 24 h w STATE.md i przygotuj briefing dla wspólnika."""
    return prompts.handoff()


@mcp.prompt()
def audit_architecture_and_cost(ctx: Context, proposal: str = "") -> str:
    """Persona architekta: koszt (limit 0 PLN), wydajność i zgodność z ADR-ami proponowanego rozwiązania."""
    return prompts.audit_architecture_and_cost(proposal, _state(ctx).code is not None)


@mcp.prompt()
def audit_security_and_privacy(ctx: Context, spec: str = "") -> str:
    """Persona recenzenta bezpieczeństwa: PII, RODO, autoryzacja, treści AI dla dzieci, reguły sensitive."""
    return prompts.audit_security_and_privacy(spec, _state(ctx).code is not None)


@mcp.prompt()
def challenge_product_hypothesis(ctx: Context, hypothesis: str = "") -> str:
    """Adwokat diabła: archiwum + metryki + feedback przeciw nowej hipotezie produktowej."""
    docs = _state(ctx).paths.docs
    has_metrics = any(p.name != "README.md" for p in (docs / METRICS).glob("*.md"))
    has_feedback = (docs / FEEDBACK).is_dir()
    return prompts.challenge_product_hypothesis(hypothesis, has_metrics, has_feedback)


@mcp.prompt()
def log_decision(ctx: Context, topic: str = "") -> str:
    """Zapisz decyzje z tej rozmowy jako notatkę (sprawdza konflikty z kanonem, tworzy propozycję na gałęzi ai/*)."""
    author, _ = user_identity(_state(ctx).paths.docs)
    return prompts.log_decision(topic, author)


@mcp.prompt()
def check_code_impact(ctx: Context, change: str = "") -> str:
    """Które moduły i ADR-y w repo kodu trzeba zaktualizować po zmianie w specyfikacji biznesowej."""
    return prompts.check_code_impact(change, _state(ctx).code is not None)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
