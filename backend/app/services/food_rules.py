"""The user's own food rules: halal, no pork, no alcohol, allergies, and the usual store.

Private data: one row, purged with everything else. Mirrors migration ``0009_france_first``.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from app.domain.food_rules import Rules, Verdict, check, check_all
from app.services import food_info

metadata = sa.MetaData()
food_rules = sa.Table(
    "food_rules",
    metadata,
    sa.Column("singleton", sa.Boolean, primary_key=True),
    sa.Column("halal", sa.Boolean, nullable=False),
    sa.Column("no_pork", sa.Boolean, nullable=False),
    sa.Column("no_alcohol", sa.Boolean, nullable=False),
    sa.Column("allergens", ARRAY(sa.Text), nullable=False),
    sa.Column("store", sa.Text),
    sa.Column("data_generation", sa.Integer, nullable=False),
)
_FIELDS = ("halal", "no_pork", "no_alcohol", "allergens", "store")
_EMPTY: dict[str, Any] = {
    "halal": False, "no_pork": False, "no_alcohol": False, "allergens": [], "store": None,
}


def get(conn: Connection) -> dict[str, Any]:
    row = conn.execute(sa.select(*(food_rules.c[f] for f in _FIELDS))).mappings().first()
    return dict(_EMPTY) if row is None else dict(row)


def put(conn: Connection, values: dict[str, Any], generation: int) -> dict[str, Any]:
    row = {f: values[f] for f in _FIELDS} | {"singleton": True, "data_generation": generation}
    conn.execute(
        pg_insert(food_rules).values(**row)
        .on_conflict_do_update(index_elements=[food_rules.c.singleton], set_=row)
    )
    return get(conn)


def load(conn: Connection) -> tuple[Rules, str | None]:
    """The rules for ``food_rules.check``, and the usual store."""
    r = get(conn)
    return Rules(r["halal"], r["no_pork"], r["no_alcohol"], frozenset(r["allergens"])), r["store"]


def _json(result: Verdict) -> dict[str, Any]:
    return {"status": result.status, "reasons": list(result.reasons), "notes": list(result.notes)}


def verdict(conn: Connection, product_ids: Iterable[int]) -> dict[str, Any] | None:
    """Do these foods, eaten together, fit the user's rules? None when no rule is set."""
    rules, _ = load(conn)
    if not rules.any:
        return None
    return _json(check_all([i.food for i in food_info.load(conn, product_ids).values()], rules))


def mark(conn: Connection, foods: Iterable[dict[str, Any]]) -> None:
    """Adds to each food of a list what its own page says about it (``rules``), so that adding it
    in one tap hides nothing."""
    foods = list(foods)
    rules, _ = load(conn)
    infos = food_info.load(conn, [f["product_id"] for f in foods]) if rules.any else {}
    for f in foods:
        f["rules"] = _json(check(infos[f["product_id"]].food, rules)) if rules.any else None
