"""check_historical_context (FR-04.6): tryb Devil's Advocate na archiwum."""
from __future__ import annotations

from typing import Any

from .config import ARCHIWUM, KANON, ROBOCZE
from .qmd import QmdBackend

HISTORICAL_STATUSES = ("superseded", "archive")


def _status_filter() -> dict[str, Any]:
    return {
        "operator": "or",
        "operands": [{"field": "status", "operator": "eq", "value": s} for s in HISTORICAL_STATUSES],
    }


async def check_historical_context(qmd: QmdBackend, idea: str, keywords: str | None, limit: int) -> dict[str, Any]:
    # Archiwum w całości + dokumenty superseded/archive, które jeszcze leżą poza archiwum/.
    archived = await qmd.query(idea, keywords=keywords, collections=[ARCHIWUM], limit=limit)
    stray = await qmd.query(idea, keywords=keywords, collections=[KANON, ROBOCZE], limit=limit, metadata_filter=_status_filter())
    seen: set[str] = set()
    merged = []
    for r in sorted(archived + stray, key=lambda x: -x["score"]):
        if r["path"] in seen:
            continue
        seen.add(r["path"])
        r["why_historical"] = r.get("reason") or (
            f"zastąpiony przez {r['superseded_by']}" if r.get("superseded_by") else "brak wpisanego powodu (pole reason); sprawdź treść"
        )
        merged.append(r)
    return {
        "idea": idea,
        "results": merged[:limit],
        "note": "To są wyłącznie dokumenty historyczne (archiwum/ i status superseded/archive). "
        "Nie traktuj ich jako obowiązujących ustaleń; porównaj z kanonem przez narzędzie search.",
    }
