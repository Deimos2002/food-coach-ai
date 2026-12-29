"""The day's foods as slices of one plate, by weight (docs/design/plate-look.md).

A day can hold 30 foods, so the same food is one slice and the small foods of a colour share
one. Drinks are left out: a glass of water would outweigh the meal. Nothing is lost, every food
is still listed under its meal.

Pure: no I/O. Decimal only.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.domain.values import Range
from app.services.search import normalize

ZERO = Decimal(0)
FULL_G = Decimal(1500)  # about the solid food of a full day; a lighter day leaves room
SMALL = Decimal("0.045")  # below this share a slice is too thin to see
_FAMILY = {
    G.FRUIT_VEG: "veg",
    G.WHOLEGRAIN: "seed", G.PULSES: "seed", G.NUTS: "seed",
    G.FISH: "fish", G.OILY_FISH: "fish",
    G.PROCESSED_MEAT: "limit", G.RED_MEAT: "limit", G.SWEET: "limit", G.SNACK: "limit",
}
_ORDER = ("veg", "seed", "fish", "limit", "rest")
_DRINKS = frozenset({G.DRINK, G.JUICE, G.SUGARY_DRINK, G.ALCOHOL})
_MILK = re.compile(r"^(?:milk|lait)\b|^(?:\S+ ){1,2}milk$")
_BROTH = re.compile(r"^(?:broth|stock|bouillon)\b")


@dataclass(frozen=True)
class PlateFood:
    name: str
    group: G | None
    grams: Range
    unit: str = "g"
    fresh: bool = False  # an idea being tried, not eaten


@dataclass(frozen=True)
class Slice:
    name: str | None  # None: several small foods
    family: str
    group: G | None
    grams: Range
    share: Decimal  # of the plate's food, 0 to 1
    foods: int
    fresh: bool


@dataclass(frozen=True)
class Plate:
    fill: Decimal  # radius of the helping, 0 to 1 of the plate
    slices: tuple[Slice, ...]


def family(group: G | None) -> str:
    return _FAMILY.get(group, "rest") if group else "rest"


def short_name(name: str) -> str:
    """ "Yogurt or fermented milk, plain" -> "Yogurt"."""
    first = re.sub(r"\s*\([^)]*\)", "", name).split(",")[0]
    return re.split(r"\s+(?:or|ou)\s+", first)[0].strip()


def _on_plate(food: PlateFood) -> bool:
    if food.unit != "g" or food.group in _DRINKS:
        return False
    label = normalize(re.sub(r"\s*\([^)]*\)", "", food.name).split(",")[0])
    if food.group is G.DAIRY:
        return not _MILK.search(label)
    return not (food.group is G.DISH and _BROTH.search(label))


def _middle(grams: Range) -> Decimal:
    return grams.lower if grams.upper is None else (grams.lower + grams.upper) / 2


def _total(grams: Iterable[Range]) -> Range:
    return sum(grams, Range.point(ZERO))


def plate(foods: Sequence[PlateFood]) -> Plate:
    """The slices, eaten food first, each colour together and the biggest first."""
    same: dict[tuple[bool, str, str], list[PlateFood]] = {}
    for f in foods:
        if _on_plate(f):
            same.setdefault((f.fresh, family(f.group), short_name(f.name)), []).append(f)
    entries = [
        (key, group[0].group, grams, _middle(grams))
        for key, group in same.items()
        if _middle(grams := _total(f.grams for f in group)) > 0
    ]
    total = sum((weight for *_, weight in entries), ZERO)
    if not total:
        return Plate(ZERO, ())

    out: list[Slice] = []
    for fresh in (False, True):
        for color in _ORDER:
            mine = sorted((e for e in entries if e[0][:2] == (fresh, color)), key=lambda e: -e[3])
            small = [e for e in mine if e[3] / total < SMALL]
            if len(small) < 2:
                small = []
            for key, group, grams, weight in mine[:len(mine) - len(small)]:
                out.append(Slice(key[2], color, group, grams, weight / total, 1, fresh))
            if small:
                weight = sum((e[3] for e in small), ZERO)
                grams = _total(e[2] for e in small)
                out.append(Slice(None, color, None, grams, weight / total, len(small), fresh))
    return Plate(min((total / FULL_G).sqrt(), Decimal(1)), tuple(out))
