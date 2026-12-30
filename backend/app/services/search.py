"""Product search that forgives accents, typos, plurals and word order (Task 13).

``search_text`` on ``product`` holds the normalized name+brand+aliases, plus the same
text with spaces removed (so "redbull" without a space still matches "red bull"). The
GIN trigram index (migration ``0003_search``) makes the ``~`` and ``LIKE`` lookups fast.

A food matches when every word of the query starts a word of its text. Only when that finds
almost nothing is the spelling corrected, from the words the catalogue itself uses.

A search may name a shop: "croissant lidl" gives Lidl's croissants, then the others.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.domain.shops import asked, shops_of


def normalize(text: str) -> str:
    """Lowercase, strip accents (NFKD, drop combining marks), collapse whitespace."""
    if text.isascii():  # nothing to strip: the coach reads 60,000 names this way
        return " ".join(text.lower().split())
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    # NFKD leaves œ/æ intact, so fold them explicitly ("oeuf" must match "Œuf").
    return " ".join(stripped.lower().replace("œ", "oe").replace("æ", "ae").split())


def search_text_for(
    name: str, brand: str | None, aliases: Sequence[str] = (), stores: str | None = None
) -> str:
    """The normalized ``name brand aliases...`` text, the same text with no spaces, and the
    shops the product comes from.

    The space-free copy lets a query typed with no spaces ("redbull peche") still match
    a name stored with spaces ("Red Bull Pêche"), since ``LIKE``/trigram similarity work
    on substrings, not tokens.
    """
    parts = [name, brand or "", *aliases]
    base = normalize(" ".join(p for p in parts if p))
    shops = shops_of(normalize(brand or ""), normalize(stores or ""))
    return " ".join([base, base.replace(" ", ""), *(s for s in shops if s not in base.split())])


def refresh_search_text(conn: Connection, product_ids: Sequence[int]) -> None:
    """Rebuild ``search_text`` from every name a product has: its own, the English one, the
    everyday ones, its category, its shops and the user's aliases."""
    rows = conn.execute(
        sa.text(
            """
            SELECT p.id, p.name, p.brand, p.name_en, p.search_text, i.category, i.stores,
                   (SELECT array_agg(a.text ORDER BY a.id) FROM alias a
                    WHERE a.product_id = p.id) AS aliases,
                   (SELECT array_agg(n ORDER BY e.id, i) FROM everyday_food e,
                           unnest(e.names) WITH ORDINALITY AS u(n, i)
                    WHERE e.product_id = p.id) AS everyday
            FROM product p LEFT JOIN product_info i ON i.product_id = p.id
            WHERE p.id = ANY(:ids)
            """
        ),
        {"ids": list(product_ids)},
    ).all()
    texts = {r.id: search_text_for(
        r.name, r.brand,
        [n for n in (r.name_en, r.category, *(r.everyday or []), *(r.aliases or [])) if n], r.stores,
    ) for r in rows}
    changed = [r.id for r in rows if texts[r.id] != r.search_text]
    if changed:
        conn.execute(
            sa.text(
                "UPDATE product p SET search_text = n.st FROM unnest(CAST(:ids AS int[]), "
                "CAST(:texts AS text[])) AS n(id, st) WHERE p.id = n.id"
            ),
            {"ids": changed, "texts": [texts[i] for i in changed]},
        )


def _escape_like(text: str) -> str:
    """Escape ``\\``, ``%`` and ``_`` so ``text`` is matched as a literal substring."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Words that say nothing about the food. Not "the": in French that is tea.
_SMALL = frozenset((
    "a", "and", "au", "aux", "avec", "d", "de", "des", "du", "en", "et", "l", "la", "le", "les",
    "of", "un", "une", "with",
))
# Words a food must really carry: "viande halal" never falls back to any meat.
_CLAIMS = frozenset(("casher", "halal", "kosher", "vegan", "vegetarien", "vegetarienne"))
_FEW = 3  # fewer hits than this, and the spelling is checked
_LONGEST = 6  # more words than this is a sentence (services/phrases.py reads those), not a food


def _words(nq: str) -> list[str]:
    """The words of a normalized query that name something."""
    words = [w for w in re.findall(r"[^\W_]+", nq) if len(w) > 1 or w.isdigit()]
    return [w for w in words if w not in _SMALL] or words


def _single(word: str) -> str:
    """The word without a plural ending: "amandes" -> "amande", "gateaux" -> "gateau"."""
    if len(word) > 3 and word.endswith(("s", "aux")):
        return word[:-1]
    return word


def _starts(word: str) -> str:
    """Matches text where ``word``, or its singular as a whole word, starts a word."""
    single = _single(word)
    return rf"\m{word}" if single == word else rf"\m(?:{word}|{single}\M)"


def _whole(word: str) -> str:
    return rf"\m{_single(word)}[sx]?\M"


def search(conn: Connection, q: str, limit: int = 20) -> list[dict[str, Any]]:
    """Active products (catalogue + user-owned) matching ``q``, best match first, then dishes.

    Review Focus 5: a query that normalizes to fewer than 2 characters never touches the
    database and returns ``[]`` immediately.

    Only products whose live ``product_state`` row has ``status = 'active'`` (Status.ACTIVE,
    spec A.6) are returned; a RETIRED or MERGED live state is excluded.
    """
    nq = normalize(q)
    if len(nq) < 2:
        return []
    words = _words(nq)[:2 * _LONGEST]
    shop, food = asked(nq)
    foods = _words(food)[:2 * _LONGEST]
    everyday = [
        (r.product_id, [_words(normalize(n)) for n in r.names])
        for r in conn.execute(sa.text("SELECT product_id, names FROM everyday_food ORDER BY id"))
    ]
    rows = _ranked(conn, nq, everyday, limit)
    dishes = _meals(conn, foods)
    if len(rows) < _FEW and len(words) <= _LONGEST:
        better = _respell(conn, foods)
        again = " ".join([*([shop] if shop else []), *better])
        if again and better != foods:
            seen = {r["product_id"] for r in rows}
            rows += [r for r in _ranked(conn, again, everyday, limit) if r["product_id"] not in seen]
        if not rows and not dishes and len(better) > 1:
            rows = _matching(conn, again, everyday, limit, every=False)
    return _hits(conn, rows[:limit]) + dishes


def _ranked(
    conn: Connection, nq: str, everyday: Sequence[tuple[int, list[list[str]]]], limit: int
) -> list[Any]:
    """The foods holding every word. When a shop is named, its products first, then the others."""
    rows = _matching(conn, nq, everyday, limit)
    shop, food = asked(nq)
    if shop and food and len(rows) < limit:
        seen = {r["product_id"] for r in rows}
        rows += [r for r in _matching(conn, food, everyday, limit) if r["product_id"] not in seen]
    return rows


def _matching(
    conn: Connection, nq: str, everyday: Sequence[tuple[int, list[list[str]]]], limit: int,
    every: bool = True,
) -> list[Any]:
    """The rows of the foods holding every word (or any), from the shop named if there is one,
    best first, copies of a packet left out."""
    shop, food = asked(nq)
    words = _words(food)[:2 * _LONGEST]
    params: dict[str, Any] = {
        "nq": food or nq, "limit": 3 * limit,
        "shop": rf"\m{shop}\M" if shop else "x^",  # the second matches nothing
        "head": rf"^[\W\d]*{_single(words[0])}[sx]?\M" if words else "^$",
    }
    tests = []
    for i, word in enumerate(words):
        params |= {f"w{i}": _starts(word), f"e{i}": _whole(word)}
        tests.append(f"p.search_text ~ :w{i}")
    claims = [t for t, w in zip(tests, words, strict=True) if w in _CLAIMS]
    where = " AND ".join(tests if every else claims) or " OR ".join(tests)
    if food and words != [food]:  # "coca cola" is also "cocacola", and "m&m" has no word to look for
        params["compact"] = _escape_like(food.replace(" ", ""))
        phrase = "p.search_text LIKE '%' || :compact || '%' ESCAPE '\\'"
        where = f"({where}) OR {phrase}" if where else phrase
    if shop:
        where = f"({where}) AND p.search_text ~ :shop" if where else "p.search_text ~ :shop"
    exact, starting = _everyday(words, everyday)
    params |= {"exact": exact, "starting": [] if exact else starting}
    whole = " + ".join(f"(p.search_text ~ :e{i})::int" for i in range(len(words))) or "0"
    score = _SCORE_SQL.format(whole=whole, words=max(len(words), 1))
    rows, seen = [], []
    for r in conn.execute(
        sa.text(_HITS_SQL.format(
            where=where, cut=_CUT_SQL.format(whole=whole), order=f"{score} DESC, p.id")), params
    ).mappings():
        if r["barcode"] is not None and not r["eaten"]:
            copy = (re.sub(r"\W", "", normalize(r["name"])), re.sub(r"\W", "", normalize(r["brand"] or "")),
                    None if r["kcal_per_100"] is None else round(r["kcal_per_100"], -1))
            if copy in seen:
                continue
            seen.append(copy)
        rows.append(r)
    return rows[:limit]


def _everyday(
    words: list[str], everyday: Sequence[tuple[int, list[list[str]]]]
) -> tuple[list[int], list[int]]:
    """Everyday foods called exactly this ("riz" is plain rice), and those whose name starts so."""
    if not words:
        return [], []
    asked = [_single(w) for w in words]
    exact, starting = [], []
    for product_id, names in everyday:
        singles = [[_single(w) for w in n] for n in names]
        if asked in singles:
            exact.append(product_id)
        elif any(n[:len(asked) - 1] == asked[:-1] and len(n) >= len(asked)
                 and n[len(asked) - 1].startswith(asked[-1]) for n in singles):
            starting.append(product_id)
    return exact, starting


def _respell(conn: Connection, words: list[str]) -> list[str]:
    """``words`` as the catalogue spells them. A word it does not know at all is left out."""
    if not words:
        return words
    # Only foods holding a word like one of these are read, by the trigram index.
    conn.execute(sa.text("SELECT set_config('pg_trgm.word_similarity_threshold', '0.5', true)"))
    like = " OR ".join(f"search_text %> :l{i}" for i in range(len(words)))
    counts = {r.word: r.n for r in conn.execute(
        sa.text(
            "SELECT word, count(*) AS n FROM product, "
            "unnest(string_to_array(regexp_replace(search_text, '[^[:alnum:]]+', ' ', 'g'), ' ')) AS word "
            f"WHERE ({like}) AND length(word) BETWEEN 2 AND 20 GROUP BY word HAVING EXISTS (SELECT 1 FROM unnest("
            "CAST(:words AS text[])) AS w WHERE starts_with(word, w) OR similarity(word, w) > 0.2)"
        ), {"words": words, **{f"l{i}": w for i, w in enumerate(words)}},
    )}
    out = []
    for word in words:
        own = counts.get(word, 0)
        near = [  # the closest word, and of two about as close the usual one: "lidl", not "lidlen"
            (ratio + math.log10(n) / 50, w) for w, n in counts.items()
            if len(word) > 3 and abs(len(w) - len(word)) < 3 and n >= 10 * own
            and (ratio := SequenceMatcher(None, word, w).ratio()) >= 0.82
        ]
        if near:
            out.append(max(near)[1])
        elif any(w.startswith(word) for w in counts):
            out.append(word)
    return out


def by_barcode(conn: Connection, barcode: str) -> dict[str, Any] | None:
    """The product with this barcode, the user's own copy first. A 12-digit code and the same
    code scanned with a leading 0 are one product."""
    bare = barcode.lstrip("0")
    codes = [bare, *(bare.zfill(n) for n in (8, 12, 13, 14))]
    row = conn.execute(
        sa.text(_HITS_SQL.format(
            where="p.barcode = ANY(:codes)", cut="", order="p.owner = 'user' DESC, p.id DESC")),
        {"codes": codes, "limit": 1},
    ).mappings().first()
    return None if row is None else _hits(conn, [row])[0]


# "le" or "leclerc" finds 20,000 products: only the most promising are scored in full. Plain
# foods, your own and those you ate always are.
_CUT_SQL = """ORDER BY
            (p.barcode IS NULL OR p.owner = 'user' OR p.id IN (SELECT resolved_product_id FROM meal_item)) DESC,
            (p.search_text ~ :head)::int + {whole} DESC, p.id
            LIMIT 2000"""

_HITS_SQL = """
        WITH found AS MATERIALIZED (SELECT p.* FROM product p WHERE {where} {cut}),
        live AS (
            SELECT DISTINCT ON (ps.product_id) ps.product_id, ps.active_revision_id
            FROM product_state ps
            WHERE ps.product_id IN (SELECT id FROM found)
              AND (ps.release_id IS NULL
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
            p.barcode AS barcode,
            EXISTS (
                SELECT 1 FROM profile_revision pr
                JOIN source_record sr ON sr.id = pr.source_record_id
                WHERE pr.id = live.active_revision_id AND sr.source = 'label'
                    AND NULLIF(sr.raw->>'chain', '') IS NOT NULL
            ) AS is_fast_food,
            p.basis_unit AS basis_unit,
            nv.lower AS kcal_per_100,
            COALESCE(hist.n, 0) AS eaten
        FROM found p
        JOIN live ON live.product_id = p.id
        LEFT JOIN nutrient_value nv
            ON nv.revision_id = live.active_revision_id AND nv.nutrient = 'energy_kcal' AND nv.known
        LEFT JOIN hist ON hist.product_id = p.id
        LEFT JOIN product_info info ON info.product_id = p.id
        ORDER BY {order}
        LIMIT :limit
"""

# How well a food answers the query: its words as whole words, how much of its name they are
# (a plain food's name is what stands before the first comma; a packet's comma lists what is in
# it), whether its name starts with them ("lait" is milk before it is "pain au lait"), and
# whether it is a plain food. A packet without calories comes last, and of a shop's products
# those that carry its name come first. A packet known to be of another food group than the
# everyday food called this loses: "lait" is dairy, so the chocolate "Lait alpin" waits.
# An everyday food called exactly this comes first, unless you often eat a packet of that name.
_SCORE_SQL = """(
        ({whole})::numeric / {words}
        + CASE WHEN p.id = ANY(CAST(:exact AS int[])) THEN 0.5 ELSE
            0.5 * word_similarity(:nq, lower(unaccent(concat_ws(' ', p.name, p.name_en, p.brand)))) END
        + (1 + 0.12 * least(COALESCE(hist.n, 0), 8)) *
          CASE WHEN p.id = ANY(CAST(:exact AS int[])) THEN 1 ELSE greatest(
            similarity(:nq, lower(unaccent(
                CASE WHEN p.barcode IS NULL THEN split_part(p.name, ',', 1) ELSE p.name END))),
            similarity(:nq, lower(unaccent(split_part(p.name_en, ',', 1)))),
            similarity(:nq, lower(unaccent(concat_ws(' ', p.name, p.brand))))
          ) END
        + CASE WHEN lower(unaccent(p.name)) ~ :head OR lower(unaccent(p.name_en)) ~ :head
                 OR p.id = ANY(CAST(:exact AS int[]) || CAST(:starting AS int[])) THEN 0.5 ELSE 0 END
        + CASE WHEN lower(unaccent(p.brand)) ~ :shop THEN 0.2 ELSE 0 END
        - CASE WHEN p.barcode IS NOT NULL AND NOT info.food_group = ANY(NULLIF(ARRAY(
                 SELECT food_group FROM product_info WHERE product_id = ANY(CAST(:exact AS int[]))), '{{}}'))
               THEN 0.3 ELSE 0 END
        + CASE WHEN p.barcode IS NULL THEN 0.3 ELSE 0 END
        - CASE WHEN nv.lower IS NULL AND p.barcode IS NOT NULL THEN 1 ELSE 0 END
        + CASE WHEN p.id = ANY(CAST(:exact AS int[])) THEN 0.2
               WHEN p.id = ANY(CAST(:starting AS int[])) THEN 0.4 ELSE 0 END
    )"""


def _hits(conn: Connection, rows: Sequence[Any]) -> list[dict[str, Any]]:
    portions: dict[int, list[dict[str, Any]]] = {}
    for p in conn.execute(
        sa.text("SELECT product_id, label, amount, kind FROM portion "
                "WHERE product_id = ANY(:ids) ORDER BY id"),
        {"ids": [r["product_id"] for r in rows]},
    ) if rows else ():
        portions.setdefault(p.product_id, []).append(
            {"label": p.label, "amount": p.amount, "kind": p.kind})
    return [
        {"type": "product",
         **{k: r[k] for k in (
             "product_id", "name", "name_en", "brand", "barcode", "is_fast_food", "basis_unit", "kcal_per_100")},
         "portions": portions.get(r["product_id"], [])}
        for r in rows
    ]


def _meals(conn: Connection, words: list[str], limit: int = 5) -> list[dict[str, Any]]:
    # shortcut: filters in Python (accent folding), fine for a curated set of hundreds of templates.
    rows = conn.execute(
        sa.text("SELECT id, name, name_en, cuisine, chain, estimate FROM meal_template ORDER BY name")
    ).mappings()

    def has_all(name: str | None) -> bool:
        own = [w for w in re.findall(r"[^\W_]+", normalize(name or ""))]
        return all(any(o.startswith(_single(w)) for o in own) for w in words)

    meals = [
        {"type": "meal", "template_id": r["id"], **{k: r[k] for k in ("name", "name_en", "cuisine", "chain", "estimate")}}
        for r in rows
        if words and (has_all(r["name"]) or has_all(r["name_en"]))
    ]
    return meals[:limit]


__all__ = [
    "by_barcode", "normalize", "refresh_search_text", "search", "search_text_for",
]
