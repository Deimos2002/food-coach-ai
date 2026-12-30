"""Swaps for a logged product: its own variants first, then the same kind of food from any
brand, and only what the user's food rules allow (France-first design).

The rules come last and fail closed. A candidate whose ingredients were never read is not
offered; it is listed in ``SwapFinder.unchecked`` so the Week screen can ask Open Food Facts
about it (``check``), and is offered from then on if it passes.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

import httpx
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.db import catalogue
from app.domain.food_rules import OK, UNSURE, check
from app.domain.quantity import Unit
from app.domain.swaps import Product, SwapCandidate, find_similar, find_swaps, normalize_name
from app.domain.values import Nutrient, NutrientValue, Qualifier, Range, Source
from app.importers.off import fetch_off_product
from app.services import food_info, food_rules
from app.services.search import _escape_like

MAX_SWAPS = 2
_LOOK_AT = 12  # best matches whose rules are checked, per product
_ASK_PER_PRODUCT = 4
MAX_LOOKUPS = 8  # Open Food Facts requests per "check"

_LIVE = """
    WITH live AS (
        SELECT DISTINCT ON (ps.product_id) ps.product_id, ps.active_revision_id
        FROM product_state ps
        WHERE (ps.release_id IS NULL
           OR ps.release_id = (SELECT release_id FROM active_release WHERE singleton))
          AND ps.status = 'active'
          {only}
        ORDER BY ps.product_id, ps.release_id ASC NULLS FIRST
    )
"""
_LIVE_PRODUCTS = _LIVE + """
    SELECT p.id, p.name, p.brand, p.basis_unit,
           nv.known, nv.lower, nv.upper, nv.qualifier, nv.source, nv.derivation,
           nv.verification
    FROM product p
    JOIN live ON live.product_id = p.id
    JOIN nutrient_value nv ON nv.revision_id = live.active_revision_id AND nv.nutrient = :n
"""
_TARGET_SQL = sa.text(_LIVE_PRODUCTS.format(only="AND ps.product_id = :pid"))
# Pre-filter by basis unit, brand presence and name: every token of the target's
# variant-stripped normalised name must occur in the candidate's ``search_text`` (the
# normalised name and brand). This only narrows; find_swaps still does the exact
# accent-insensitive brand and variant-name comparison.
_VARIANTS_SQL = _LIVE_PRODUCTS.format(
    only="AND ps.product_id IN (SELECT c.id FROM product c"
    " WHERE c.basis_unit = :bu AND c.id <> :pid"
    " AND (c.brand IS NOT NULL) = CAST(:has_brand AS boolean) {tokens})"
) + " ORDER BY p.id"
_CATEGORY_SQL = sa.text(
    _LIVE.format(
        only="AND ps.product_id IN (SELECT product_id FROM product_info WHERE category = :cat)"
    )
    + """
    SELECT p.id, p.name, p.brand, p.basis_unit, i.stores, nv.nutrient, nv.lower, nv.upper
    FROM product p
    JOIN live ON live.product_id = p.id
    JOIN product_info i ON i.product_id = p.id
    JOIN nutrient_value nv ON nv.revision_id = live.active_revision_id AND nv.known
         AND nv.nutrient = ANY(:nutrients)
    WHERE p.basis_unit = :bu AND p.owner = 'catalogue'
    """
)
_COMPARED = (
    Nutrient.ENERGY_KCAL, Nutrient.SUGARS, Nutrient.SALT, Nutrient.SATURATED_FAT,
)


def _candidate(row: Mapping[str, Any]) -> SwapCandidate:
    return SwapCandidate(
        product_id=row["id"], name=row["name"], brand=row["brand"],
        basis_unit=Unit(row["basis_unit"]), value=catalogue.row_to_value(row),
    )


def _shelf_name(p: Product) -> str:
    brand = (p.brand or "").split(",")[0].strip()
    return f"{p.name} ({brand})" if brand and brand.lower() not in p.name.lower() else p.name


class SwapFinder:
    """Swap lookups for one request, cached, on one connection."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn
        self._rules, self._store = food_rules.load(conn)
        self._cache: dict[tuple[int, Nutrient], tuple[SwapCandidate | None, list]] = {}
        self._categories: dict[tuple[str, str], list[Product]] = {}
        self.unchecked: list[int] = []

    def __call__(
        self, product_id: int, nutrient: Nutrient
    ) -> tuple[SwapCandidate | None, list[SwapCandidate]]:
        key = (product_id, nutrient)
        if key not in self._cache:
            self._cache[key] = self._find(product_id, nutrient)
        return self._cache[key]

    def _find(self, product_id: int, nutrient: Nutrient):
        params = {"n": nutrient.value, "pid": product_id}
        row = self._conn.execute(_TARGET_SQL, params).mappings().first()
        if row is None:  # not live any more, or no value for N: never guess
            return None, []
        target = _candidate(row)
        tokens = {f"t{i}": f"%{_escape_like(t)}%" for i, t in enumerate(normalize_name(row["name"]).split())}
        variants = find_swaps(target, [_candidate(r) for r in self._conn.execute(
            sa.text(_VARIANTS_SQL.format(tokens="".join(f" AND c.search_text LIKE :{t}" for t in tokens))),
            {**params, "bu": row["basis_unit"], "has_brand": row["brand"] is not None, **tokens},
        ).mappings()])
        similar = self._similar(product_id, nutrient, row["basis_unit"])
        known = {v.product_id for v in variants}
        ranked = variants + [s for s in similar if s.product_id not in known][:_LOOK_AT]
        return target, self._allowed(ranked)

    def _similar(self, product_id: int, nutrient: Nutrient, unit: str) -> list[SwapCandidate]:
        info = food_info.load(self._conn, [product_id])[product_id]
        if not info.category:
            return []
        products = self._category(info.category, unit)
        target = next((p for p in products if p.product_id == product_id), None)
        if target is None:  # the user's own import: same category, not in the catalogue
            return []
        return [
            SwapCandidate(
                p.product_id, _shelf_name(p), p.brand, p.basis_unit,
                NutrientValue(True, p.values[nutrient], Qualifier.NONE, Source.OFF_CONTRIBUTOR),
                p.at_store,
            )
            for p in find_similar(target, products, nutrient)
        ]

    def _category(self, category: str, unit: str) -> list[Product]:
        key = (category, unit)
        if key not in self._categories:
            rows: dict[int, dict[str, Any]] = {}
            store = (self._store or "").lower()
            for r in self._conn.execute(_CATEGORY_SQL, {
                "cat": category, "bu": unit, "nutrients": [n.value for n in _COMPARED],
            }).mappings():
                p = rows.setdefault(r["id"], {
                    "name": r["name"], "brand": r["brand"], "values": {},
                    "at_store": bool(store) and store in (r["stores"] or "").lower(),
                })
                p["values"][Nutrient(r["nutrient"])] = Range(r["lower"], r["upper"])
            self._categories[key] = [
                Product(pid, p["name"], p["brand"], Unit(unit), p["values"], p["at_store"])
                for pid, p in rows.items()
            ]
        return self._categories[key]

    def _allowed(self, ranked: list[SwapCandidate]) -> list[SwapCandidate]:
        infos = food_info.load(self._conn, [c.product_id for c in ranked])
        allowed: list[SwapCandidate] = []
        to_ask: list[int] = []
        for c in ranked:
            info = infos[c.product_id]
            verdict = check(info.food, self._rules)
            if verdict.status == OK:
                allowed.append(c)
                if len(allowed) == MAX_SWAPS:
                    return allowed
            elif verdict.status == UNSURE and not info.checked:
                to_ask.append(c.product_id)
        self.unchecked += [p for p in to_ask[:_ASK_PER_PRODUCT] if p not in self.unchecked]
        return allowed


async def look_up(barcodes: Mapping[int, str]) -> list[dict[str, Any]]:
    """Ask Open Food Facts what each product is made of. One that fails is left for later."""
    gate = asyncio.Semaphore(4)

    async def one(client: httpx.AsyncClient, pid: int, barcode: str) -> dict[str, Any] | None:
        async with gate:
            try:
                record = await fetch_off_product(client, barcode)
            except (httpx.HTTPError, ValueError):
                return None
        return food_info.details(pid, record or {})

    async with httpx.AsyncClient(timeout=10) as client:
        rows = await asyncio.gather(*(one(client, p, b) for p, b in barcodes.items()))
    return [r for r in rows if r is not None]
