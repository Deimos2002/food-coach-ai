"""Accent/typo-tolerant product search (Task 13).

``search_text`` on ``product`` holds the normalized name+brand+aliases, plus the same
text with spaces removed (so "redbull" without a space still matches "red bull"). The
GIN trigram index (migration ``0003_search``) makes ``%`` (similarity) and ``LIKE``
lookups fast.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.domain.values import Nutrient


def normalize(text: str) -> str:
    """Lowercase, strip accents (NFKD, drop combining marks), collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    # NFKD leaves œ/æ intact, so fold them explicitly ("oeuf" must match "Œuf").
    return " ".join(stripped.lower().replace("œ", "oe").replace("æ", "ae").split())


def search_text_for(name: str, brand: str | None, aliases: Sequence[str] = ()) -> str:
    """The normalized ``name brand aliases...`` text, plus the same text with no spaces.

    The space-free copy lets a query typed with no spaces ("redbull peche") still match
    a name stored with spaces ("Red Bull Pêche"), since ``LIKE``/trigram similarity work
    on substrings, not tokens.
    """
    parts = [name, brand or "", *aliases]
    base = normalize(" ".join(p for p in parts if p))
    return f"{base} {base.replace(' ', '')}"


def refresh_search_text(conn: Connection, product_ids: Sequence[int]) -> None:
    """Rebuild ``search_text`` from every name a product has: its own, the English one, the
    everyday ones and the user's aliases."""
    rows = conn.execute(
        sa.text(
            """
            SELECT p.id, p.name, p.brand, p.name_en,
                   (SELECT array_agg(a.text ORDER BY a.id) FROM alias a
                    WHERE a.product_id = p.id) AS aliases,
                   (SELECT array_agg(n ORDER BY e.id, i) FROM everyday_food e,
                           unnest(e.names) WITH ORDINALITY AS u(n, i)
                    WHERE e.product_id = p.id) AS everyday
            FROM product p WHERE p.id = ANY(:ids)
            """
        ),
        {"ids": list(product_ids)},
    ).all()
    if rows:
        conn.execute(
            sa.text("UPDATE product SET search_text = :st WHERE id = :p"),
            [
                {"p": r.id, "st": search_text_for(
                    r.name, r.brand,
                    [n for n in (r.name_en, *(r.everyday or []), *(r.aliases or [])) if n],
                )}
                for r in rows
            ],
        )


def _escape_like(text: str) -> str:
    """Escape ``\\``, ``%`` and ``_`` so ``text`` is matched as a literal substring."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search(conn: Connection, q: str, limit: int = 20) -> list[dict[str, Any]]:
    """Active products (catalogue + user-owned) matching ``q``, best match first.

    Review Focus 5: a query that normalizes to fewer than 2 characters never touches the
    database and returns ``[]`` immediately.

    Only products whose live ``product_state`` row has ``status = 'active'`` (Status.ACTIVE,
    spec A.6) are returned; a RETIRED or MERGED live state is excluded.
    """
    nq = normalize(q)
    if len(nq) < 2:
        return []
    # A plain word ("riz", "oeuf") means the plain food, not the packet that mentions it.
    first = _everyday(conn, nq)
    plain = {
        r["product_id"]: _hit(conn, r)
        for r in conn.execute(
            sa.text(_HITS_SQL.format(where="p.id = ANY(:ids)")),
            {"nq": nq, "ids": first, "limit": limit},
        ).mappings()
    } if first else {}
    rows = conn.execute(
        sa.text(_HITS_SQL.format(
            where="p.search_text % :nq OR p.search_text LIKE '%' || :like_nq || '%' ESCAPE '\\'"
        )),
        {"nq": nq, "like_nq": _escape_like(nq), "limit": limit},
    ).mappings().all()
    hits = [plain[i] for i in first if i in plain]
    hits += [_hit(conn, r) for r in rows if r["product_id"] not in plain]
    return hits[:limit] + _meals(conn, nq)


def _everyday(conn: Connection, nq: str) -> list[int]:
    """Everyday foods named exactly like the query, or starting with it, exact names first."""
    found: dict[int, bool] = {}
    for r in conn.execute(sa.text("SELECT product_id, names FROM everyday_food ORDER BY id")):
        names = [normalize(n) for n in r.names]
        if any(n.startswith(nq) for n in names):
            found[r.product_id] = nq.rstrip("sx") not in [n.rstrip("sx") for n in names]
    return sorted(found, key=lambda i: found[i])[:6]


def by_barcode(conn: Connection, barcode: str) -> dict[str, Any] | None:
    """The product with this barcode, the user's own copy first. A 12-digit code and the same
    code scanned with a leading 0 are one product."""
    bare = barcode.lstrip("0")
    codes = [bare, *(bare.zfill(n) for n in (8, 12, 13, 14))]
    row = conn.execute(
        sa.text(_HITS_SQL.format(where="p.barcode = ANY(:codes)")
                .replace("ORDER BY sim DESC", "ORDER BY p.owner = 'user' DESC, p.id DESC")),
        {"nq": "", "codes": codes, "limit": 1},
    ).mappings().first()
    return None if row is None else _hit(conn, row)


_HITS_SQL = """
        WITH live AS (
            SELECT DISTINCT ON (ps.product_id) ps.product_id, ps.active_revision_id
            FROM product_state ps
            WHERE (ps.release_id IS NULL
               OR ps.release_id = (SELECT release_id FROM active_release WHERE singleton))
              AND ps.status = 'active'
            ORDER BY ps.product_id, ps.release_id ASC NULLS FIRST
        ),
        hist AS (
            SELECT resolved_product_id AS product_id, count(*) AS n
            FROM meal_item
            GROUP BY resolved_product_id
        )
        SELECT
            p.id AS product_id,
            p.name AS name,
            p.name_en AS name_en,
            p.brand AS brand,
            EXISTS (
                SELECT 1 FROM profile_revision pr
                JOIN source_record sr ON sr.id = pr.source_record_id
                WHERE pr.id = live.active_revision_id AND sr.source = 'label'
                    AND NULLIF(sr.raw->>'chain', '') IS NOT NULL
            ) AS is_fast_food,
            p.basis_unit AS basis_unit,
            nv.lower AS kcal_per_100,
            COALESCE(hist.n, 0) AS history_count,
            similarity(p.search_text, :nq) AS sim
        FROM product p
        JOIN live ON live.product_id = p.id
        LEFT JOIN nutrient_value nv
            ON nv.revision_id = live.active_revision_id AND nv.nutrient = 'energy_kcal' AND nv.known
        LEFT JOIN hist ON hist.product_id = p.id
        WHERE {where}
        ORDER BY sim DESC, history_count DESC
        LIMIT :limit
"""


def _hit(conn: Connection, row: Any) -> dict[str, Any]:
    kcal = row["kcal_per_100"]
    return {
        "type": "product",
        "product_id": row["product_id"],
        "name": row["name"],
        "name_en": row["name_en"],
        "brand": row["brand"],
        "is_fast_food": row["is_fast_food"],
        "basis_unit": row["basis_unit"],
        "portions": _portions(conn, row["product_id"]),
        "kcal_per_100": None if kcal is None else kcal if isinstance(kcal, Decimal) else Decimal(str(kcal)),
    }


def _meals(conn: Connection, nq: str, limit: int = 5) -> list[dict[str, Any]]:
    # shortcut: filters in Python (accent folding), fine for a curated set of hundreds of templates.
    rows = conn.execute(
        sa.text("SELECT id, name, name_en, cuisine, chain, estimate FROM meal_template ORDER BY name")
    ).mappings()
    meals = [
        {"type": "meal", "template_id": r["id"], **{k: r[k] for k in ("name", "name_en", "cuisine", "chain", "estimate")}}
        for r in rows
        if nq in normalize(r["name"]) or (r["name_en"] and nq in normalize(r["name_en"]))
    ]
    return meals[:limit]


def _portions(conn: Connection, product_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        sa.text(
            "SELECT label, amount, kind FROM portion WHERE product_id = :p ORDER BY id"
        ),
        {"p": product_id},
    ).mappings()
    return [{"label": r["label"], "amount": r["amount"], "kind": r["kind"]} for r in rows]


__all__ = [
    "Nutrient", "by_barcode", "normalize", "refresh_search_text", "search", "search_text_for",
]
