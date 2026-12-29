"""Deterministic catalogue swaps (spec §2.5).

Pure domain logic, no I/O. The lookup never guesses: both values must be known with a
finite upper bound, and nothing is offered across basis units.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from app.domain.quantity import Unit
from app.domain.values import Nutrient, NutrientValue, Range
from app.services.search import normalize

VARIANT_WORDS = [
    "sans sucres",
    "sans sucre",
    "zero",
    "zéro",
    "0%",
    "light",
    "allégé",
    "sugarfree",
    "sugar free",
    "diet",
    "réduit en sel",
    "sans sel ajouté",
]

_SEVENTY_PCT = Decimal("0.7")

# "0% sucres"/"0% sucre" ("0% sugars") is the same claim as "sans sucres" ("no added
# sugars") on French labels; matched as a unit so "0%" doesn't leave a stray "sucres".
_MATCH_PHRASES = [*VARIANT_WORDS, "0% sucres", "0% sucre"]

# Longest phrases first, so a multi-word variant phrase is removed whole rather than
# leaving a stray word behind if a shorter phrase happened to match first.
_SORTED_VARIANT_WORDS = sorted((normalize(w) for w in _MATCH_PHRASES), key=len, reverse=True)

# Token-aware: a variant word is only removed when it isn't glued to other word/percent
# characters, so "zero" inside "zerotti" is left alone, while "0%" still matches on its
# own boundaries.
_VARIANT_PATTERN = re.compile(
    "(?<![\\w%])(?:" + "|".join(re.escape(w) for w in _SORTED_VARIANT_WORDS) + ")(?![\\w%])"
)


def normalize_name(name: str) -> str:
    """Lowercase, strip accents, drop whole-token variant words and collapse whitespace."""
    normalized = normalize(name)
    stripped = _VARIANT_PATTERN.sub(" ", normalized)
    return " ".join(stripped.split())


@dataclass(frozen=True)
class SwapCandidate:
    product_id: int
    name: str
    brand: str | None
    basis_unit: Unit
    value: NutrientValue
    at_store: bool = False


def _normalized_brand(brand: str | None) -> str | None:
    return None if brand is None else normalize(brand)


def find_swaps(
    target: SwapCandidate, candidates: list[SwapCandidate], max_n: int = 2
) -> list[SwapCandidate]:
    """Up to ``max_n`` deterministic variant swaps for ``target``, cheapest first."""
    target_brand = _normalized_brand(target.brand)
    target_name = normalize_name(target.name)

    if not target.value.known or target.value.range is None:
        return []
    target_lower = target.value.range.lower

    results: list[SwapCandidate] = []
    for candidate in candidates:
        if candidate.product_id == target.product_id:
            continue
        candidate_brand = _normalized_brand(candidate.brand)
        if candidate_brand != target_brand:
            continue
        if normalize_name(candidate.name) != target_name:
            continue
        if candidate.basis_unit != target.basis_unit:
            continue
        if not candidate.value.known or candidate.value.range is None:
            continue
        candidate_upper = candidate.value.range.upper
        if candidate_upper is None:
            continue
        if candidate_upper <= target_lower * _SEVENTY_PCT:
            results.append(candidate)

    results.sort(key=lambda c: (c.value.range.upper, c.name))
    return results[:max_n]


# --- the same kind of food from any brand (France-first design) ------------------------------

# Nutrients a swap may not make worse, with the slack (per 100) that rounding explains.
_NOT_WORSE = {
    Nutrient.SUGARS: Decimal(1), Nutrient.SALT: Decimal("0.1"),
    Nutrient.SATURATED_FAT: Decimal("0.5"), Nutrient.ENERGY_KCAL: Decimal(20),
}
_FILLER = frozenset(
    ["les", "des", "aux", "avec", "pour", "bio", "sans", "une", "sur", "par", "the", "and", "with", "for", "lot", "pack", "format", "maxi", "mini", "familial", "recette", "saveur", "gout", "nature"]
)


@dataclass(frozen=True)
class Product:
    """A catalogue product with its per-100 ranges. ``None`` is unknown."""

    product_id: int
    name: str
    brand: str | None
    basis_unit: Unit
    values: Mapping[Nutrient, Range | None]
    at_store: bool = False


def _tokens(p: Product) -> set[str]:
    brand = set(re.findall(r"[a-z]{3,}", normalize(p.brand or "")))
    return set(re.findall(r"[a-z]{3,}", normalize_name(p.name))) - _FILLER - brand


def _plausible(p: Product, nutrient: Nutrient) -> bool:
    """A 0 on a food with real energy is usually an empty field typed as 0, unless the name
    claims it ("sans sucres")."""
    value = p.values.get(nutrient)
    if value is None or value.upper != 0:
        return True
    kcal = p.values.get(Nutrient.ENERGY_KCAL)
    water = kcal is not None and kcal.upper is not None and kcal.upper <= 5
    return water or normalize_name(p.name) != " ".join(normalize(p.name).split())


def find_similar(target: Product, candidates: list[Product], nutrient: Nutrient) -> list[Product]:
    """Products of the target's own category with at least 30% less ``nutrient`` and nothing
    else worse, best match first: closest name, then the user's store, then the lowest value.

    A value that is unknown on either side is a reason not to offer the swap."""
    mine = target.values.get(nutrient)
    words = _tokens(target)
    if mine is None or not words:
        return []
    out: list[tuple[Decimal, bool, Decimal, Product]] = []
    for c in candidates:
        value = c.values.get(nutrient)
        if (
            c.product_id == target.product_id or c.basis_unit != target.basis_unit
            or value is None or value.upper is None
            or value.upper > mine.lower * _SEVENTY_PCT or not _plausible(c, nutrient)
        ):
            continue
        worse = False
        for other, slack in _NOT_WORSE.items():
            if other is nutrient:
                continue
            a, b = target.values.get(other), c.values.get(other)
            if a is None or b is None or b.upper is None or (
                b.upper > a.lower * Decimal("1.1") + slack
            ):
                worse = True
                break
        theirs = _tokens(c)
        shared = words & theirs
        if worse or not shared:
            continue
        closeness = Decimal(len(shared)) / len(words | theirs)
        out.append((-closeness, not c.at_store, value.upper, c))
    out.sort(key=lambda x: (x[0], x[1], x[2], x[3].name, x[3].product_id))
    seen: set[str] = set()
    unique = []
    for *_, c in out:  # the same product in two package sizes is one idea
        label = f"{normalize_name(c.name)}|{normalize(c.brand or '')}"
        if label not in seen:
            seen.add(label)
            unique.append(c)
    return unique
