"""Turns a typed sentence into foods the user can confirm and log.

A food it is sure of comes back as one choice. Anything else comes back as a few choices from
search, or none: the app asks, it does not guess. Nothing is logged here.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.domain.phrase import Amount, Everyday, Lexicon, Phrase, read_sentence, usual
from app.services import food_info
from app.services.food_rules import verdict
from app.services.search import search
from app.services.templates import get_template

MAX_FOODS = 20
_OPTIONS = 4

# The user's own aliases come first, so they win over the built-in names.
_NAMES_SQL = sa.text(
    """
    SELECT product_id, names, portion, piece, slice FROM (
        SELECT 0 AS rank, a.id, a.product_id, ARRAY[a.text] AS names,
               COALESCE((SELECT amount FROM portion WHERE product_id = a.product_id
                         ORDER BY id LIMIT 1), 100) AS portion,
               NULL::numeric AS piece, NULL::numeric AS slice
        FROM alias a
        UNION ALL
        SELECT 1, e.id, e.product_id, e.names, e.portion, e.piece, e.slice FROM everyday_food e
    ) n
    WHERE EXISTS (SELECT 1 FROM product_state s WHERE s.product_id = n.product_id
                  AND s.status = 'active' AND (s.release_id IS NULL OR s.release_id =
                      (SELECT release_id FROM active_release WHERE singleton)))
    ORDER BY rank, id
    """
)


def _item(product_id: int, name: str, unit: str, a: Amount) -> dict[str, Any]:
    amount = a.ml if unit == "ml" and a.ml is not None else a.grams
    said = a.lower is None or amount is a.ml
    return {
        "product_id": product_id, "name": name, "unit": unit, "amount": amount,
        "lower": None if said else a.lower, "upper": None if said else a.upper,
        "quantity_source": "user_estimate",
    }


def _dish(conn: Connection, template_id: int, p: Phrase) -> dict[str, Any] | None:
    template = get_template(conn, template_id)
    if template is None:
        return None
    # shortcut: "deux ratatouilles" is one serving; the amounts are editable before logging.
    total = sum((i["grams"] for i in template["items"]), Decimal(0))
    scale = p.amount.grams / total if p.amount.typed and total else Decimal(1)
    items = [
        _item(i["product_id"], i["name_en"] or i["name"], "g",
              Amount((i["grams"] * scale).quantize(Decimal("0.1"))))
        for i in template["items"]
    ]
    return {"label": template["name"], "dish": template["name"], "items": items}


def _amount(hit: dict[str, Any], p: Phrase) -> Amount:
    """The label's own serving, or a small package ("un yaourt"), unless a weight was typed."""
    if not p.amount.typed:
        for portion in hit["portions"]:
            # shortcut: a package over 200 g is taken as several servings, not one.
            if portion["kind"] != "package" or portion["amount"] <= 200:
                return Amount(portion["amount"])
    return p.amount


def _options(conn: Connection, p: Phrase) -> list[dict[str, Any]]:
    out = []
    for hit in search(conn, p.food, limit=_OPTIONS):
        if hit["type"] == "meal":
            option = _dish(conn, hit["template_id"], p)
        else:
            name = hit["name_en"] or hit["name"]
            label = f"{name} ({hit['brand']})" if hit["brand"] else name
            option = {"label": label, "dish": None, "items": [
                _item(hit["product_id"], name, hit["basis_unit"], _amount(hit, p))
            ]}
        if option:
            out.append(option)
    return out


def parse(conn: Connection, text: str) -> list[dict[str, Any]]:
    lexicon = Lexicon(
        Everyday(r.product_id, tuple(r.names), r.portion, r.piece, r.slice)
        for r in conn.execute(_NAMES_SQL)
    )
    dishes = Lexicon(
        Everyday(r.id, tuple(n for n in (r.name, r.name_en) if n), Decimal(100))
        for r in conn.execute(sa.text("SELECT id, name, name_en FROM meal_template ORDER BY id"))
    )
    phrases = read_sentence(text, lexicon)[:MAX_FOODS]
    mixed = {i: lexicon.cover(p.food) for i, p in enumerate(phrases) if not p.match}
    matched = {f.product_id for foods in mixed.values() for f in foods}
    matched |= {p.match.product_id for p in phrases if p.match}
    rows = {r.id: r for r in conn.execute(
        sa.text("SELECT id, name, name_en, basis_unit FROM product WHERE id = ANY(:ids)"),
        {"ids": list(matched)},
    )}

    def known(foods: list[Everyday], amounts: list[Amount]) -> dict[str, Any]:
        label = " + ".join(f.names[0] for f in foods)
        items = []
        for f, a in zip(foods, amounts, strict=True):
            row = rows[f.product_id]
            items.append(_item(row.id, row.name_en or row.name, row.basis_unit, a))
        return {"label": label[:1].upper() + label[1:], "dish": None, "items": items}

    out = []
    for i, p in enumerate(phrases):
        if p.match:
            choices = [known([p.match], [p.amount])]
        elif dish := dishes.exact(p.food):
            choices = [c for c in [_dish(conn, dish.product_id, p)] if c]
        else:
            choices = _options(conn, p)
            if mixed[i]:
                choices.append(known(mixed[i], [usual(f) for f in mixed[i]]))
        for c in choices:
            c["rules"] = verdict(conn, [i["product_id"] for i in c["items"]])
            food_info.mark(conn, c["items"])
        sure = p.match is not None or (len(choices) == 1 and choices[0]["dish"] is not None)
        out.append({"text": p.text, "sure": sure, "choices": choices})
    return out
