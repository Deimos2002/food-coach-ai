"""Product search that forgives accents, typos, plurals and word order (Task 13).

``search_text`` on ``product`` holds the normalized name+brand+aliases, plus the same
text with spaces removed (so "redbull" without a space still matches "red bull"). The
GIN trigram index (migration ``0003_search``) makes the ``~`` and ``LIKE`` lookups fast.

A food matches when every word of the query starts a word of its text. Only when that finds
almost nothing is the spelling corrected, from the words the catalogue itself uses.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection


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
    everyday = [
        (r.product_id, [_words(normalize(n)) for n in r.names])
        for r in conn.execute(sa.text("SELECT product_id, names FROM everyday_food ORDER BY id"))
    ]
    rows = _matching(conn, nq, words, everyday, limit)
    dishes = _meals(conn, words)
    if len(rows) < _FEW and len(words) <= _LONGEST:
        better = _respell(conn, words)
        if better and better != words:
            seen = {r["product_id"] for r in rows}
            rows += [r for r in _matching(conn, " ".join(better), better, everyday, limit)
                     if r["product_id"] not in seen]
        if not rows and not dishes and len(better) > 1:
            rows = _matching(conn, " ".join(better), better, everyday, limit, every=False)
    return _hits(conn, rows[:limit]) + dishes


def _matching(
    conn: Connection, nq: str, words: list[str],
    everyday: Sequence[tuple[int, list[list[str]]]], limit: int, every: bool = True,
) -> list[Any]:
    """The rows of the foods holding every word (or any), best first, copies of a packet left out."""
    params: dict[str, Any] = {"nq": nq, "limit": 3 * limit}
    tests = []
    for i, word in enumerate(words):
        params |= {f"w{i}": _starts(word), f"e{i}": _whole(word)}
        tests.append(f"p.search_text ~ :w{i}")
    claims = [t for t, w in zip(tests, words, strict=True) if w in _CLAIMS]
    where = " AND ".join(tests if every else claims) or " OR ".join(tests)
    if words != [nq]:  # "coca cola" is also "cocacola", and "m&m" has no word to look for
        params["compact"] = _escape_like(nq.replace(" ", ""))
        phrase = "p.search_text LIKE '%' || :compact || '%' ESCAPE '\\'"
        where = f"({where}) OR {phrase}" if where else phrase
    exact, starting = _everyday(words, everyday)
    params |= {"exact": exact, "starting": [] if exact else starting}
    whole = " + ".join(f"(p.search_text ~ :e{i})::int" for i in range(len(words))) or "0"
    score = _SCORE_SQL.format(whole=whole, words=max(len(words), 1))
    rows, seen = [], []
    for r in conn.execute(
        sa.text(_HITS_SQL.format(where=where, order=f"{score} DESC, p.id")), params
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
    counts = {r.word: r.n for r in conn.execute(
        sa.text(
            "SELECT word, count(*) AS n FROM product, "
            "unnest(string_to_array(regexp_replace(search_text, '[^[:alnum:]]+', ' ', 'g'), ' ')) AS word "
            "WHERE length(word) BETWEEN 2 AND 20 GROUP BY word HAVING EXISTS (SELECT 1 FROM unnest("
            "CAST(:words AS text[])) AS w WHERE starts_with(word, w) OR similarity(word, w) > 0.2)"
        ), {"words": words},
    )}
    out = []
    for word in words:
        own = counts.get(word, 0)
        near = [
            (ratio, n, w) for w, n in counts.items()
            if len(word) > 3 and abs(len(w) - len(word)) < 3 and n >= 10 * own
            and (ratio := SequenceMatcher(None, word, w).ratio()) >= 0.82
        ]
        if near:
            out.append(max(near)[2])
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
            where="p.barcode = ANY(:codes)", order="p.owner = 'user' DESC, p.id DESC")),
        {"codes": codes, "limit": 1},
    ).mappings().first()
    return None if row is None else _hits(conn, [row])[0]


_HITS_SQL = """
        WITH found AS MATERIALIZED (SELECT p.* FROM product p WHERE {where}),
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
        ORDER BY {order}
        LIMIT :limit
"""

# How well a food answers the query: its words as whole words, how much of its name they are
# (its name is what stands before the first comma), and whether it is a plain food.
# An everyday food called exactly this comes first, unless you often eat a packet of that name.
_SCORE_SQL = """(
        ({whole})::numeric / {words}
        + CASE WHEN p.id = ANY(CAST(:exact AS int[])) THEN 0.5 ELSE
            0.5 * word_similarity(:nq, lower(unaccent(concat_ws(' ', p.name, p.name_en, p.brand)))) END
        + (1 + 0.12 * least(COALESCE(hist.n, 0), 8)) *
          CASE WHEN p.id = ANY(CAST(:exact AS int[])) THEN 1 ELSE greatest(
            similarity(:nq, lower(unaccent(split_part(p.name, ',', 1)))),
            similarity(:nq, lower(unaccent(split_part(p.name_en, ',', 1)))),
            similarity(:nq, lower(unaccent(concat_ws(' ', split_part(p.name, ',', 1), p.brand))))
          ) END
        + CASE WHEN p.barcode IS NULL THEN 0.3 ELSE 0 END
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
             "product_id", "name", "name_en", "brand", "is_fast_food", "basis_unit", "kcal_per_100")},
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
