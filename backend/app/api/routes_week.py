"""Week screen routes: guideline cards (coach Task 3, spec §2.3) and the week (Task 4, §2.7).

Cards are reference data, not user data: verifying one only sets ``verified_by_user_at``.
A rule may cite a card only once it is verified (A37).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

from app.api.auth import get_current_user
from app.coach.factsheet import build_fact_sheet, build_guide, complete_days
from app.db.engine import get_engine
from app.domain.food_guide import SOURCE_URL
from app.domain.week_rules import iso_week_days
from app.services import food_info
from app.services.logging import snapshot_connection
from app.services.privacy import jsonable
from app.services.swaps import MAX_LOOKUPS, SwapFinder, look_up
from app.services.trends import trends

router = APIRouter(dependencies=[Depends(get_current_user)])


def get_db_engine() -> Engine:
    return get_engine()


_engine = Depends(get_db_engine)

_COLUMNS = (
    "id, source_org, title, quote, url, retrieved_on, threshold, unit, notes, verified_by_user_at"
)


def _row(row: Any) -> dict[str, Any]:
    return {k: jsonable(v) for k, v in row.items()}


@router.get("/cards")
def list_cards(engine: Engine = _engine) -> list[dict[str, Any]]:
    with engine.connect() as c:
        rows = c.execute(sa.text(f"SELECT {_COLUMNS} FROM guideline_card ORDER BY id")).mappings()
        return [_row(r) for r in rows]


_VERIFY = sa.text(
    "UPDATE guideline_card SET verified_by_user_at = now() WHERE id = :id RETURNING " + _COLUMNS
)
_UNVERIFY = sa.text(
    "UPDATE guideline_card SET verified_by_user_at = NULL WHERE id = :id RETURNING " + _COLUMNS
)


def _set_verified(engine: Engine, card_id: str, statement: sa.TextClause) -> Any:
    with engine.begin() as c:
        row = c.execute(statement, {"id": card_id}).mappings().one_or_none()
    if row is None:
        return JSONResponse(status_code=404, content={"detail": "card not found"})
    return _row(row)


@router.post("/cards/{card_id}/verify")
def verify_card(card_id: str, engine: Engine = _engine) -> Any:
    return _set_verified(engine, card_id, _VERIFY)


@router.post("/cards/{card_id}/unverify")
def unverify_card(card_id: str, engine: Engine = _engine) -> Any:
    return _set_verified(engine, card_id, _UNVERIFY)


@router.get("/week/{iso_week}")
def get_week(iso_week: str, engine: Engine = _engine) -> Any:
    """The week's fact sheet (with ``item_refs`` for the screen), complete-day count and cards.

    One read-only snapshot, so the sheet, the count, the food guide and the cards agree.
    """
    try:
        iso_week_days(iso_week)
    except ValueError as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc)})
    with snapshot_connection(engine) as conn:
        finder = SwapFinder(conn)
        sheet = build_fact_sheet(conn, iso_week, finder)
        count = complete_days(conn, iso_week)
        guide = build_guide(conn, iso_week)
        cards = [
            _row(r)
            for r in conn.execute(
                sa.text(f"SELECT {_COLUMNS} FROM guideline_card ORDER BY id")
            ).mappings()
        ]
    return {
        "fact_sheet": sheet, "complete_days": count, "cards": cards,
        "guide": {"source_url": SOURCE_URL, "lines": guide},
        "swaps_to_check": len(finder.unchecked),
    }


@router.get("/trends")
def get_trends(
    day: date, weeks: Annotated[int, Query(ge=1, le=26)] = 12, engine: Engine = _engine
) -> Any:
    """The ``weeks`` weeks up to the one holding ``day``, the user's local date."""
    with snapshot_connection(engine) as conn:
        return trends(conn, day, weeks)


@router.post("/week/{iso_week}/check-swaps")
async def check_swaps(iso_week: str, engine: Engine = _engine) -> Any:
    """Read the ingredients of the best swap candidates on Open Food Facts, a few at a time.

    Only barcodes of catalogue products are sent, nothing about the user.
    """
    try:
        iso_week_days(iso_week)
    except ValueError as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    def pending() -> dict[int, str]:
        with snapshot_connection(engine) as conn:
            finder = SwapFinder(conn)
            build_fact_sheet(conn, iso_week, finder)
            return dict(conn.execute(
                sa.text("SELECT id, barcode FROM product WHERE id = ANY(:ids) AND barcode IS NOT NULL"),
                {"ids": finder.unchecked[:MAX_LOOKUPS]},
            ).all())

    def store(rows: list[dict[str, Any]]) -> None:
        with engine.begin() as conn:
            food_info.save(conn, rows)

    rows = await look_up(await run_in_threadpool(pending))
    await run_in_threadpool(store, rows)
    return {"checked": len(rows)}
