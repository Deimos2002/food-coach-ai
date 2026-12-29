"""Reads what someone typed ("2 œufs, une tranche de pain complet et un café") as foods with
amounts. French or English, no language model: instant, free, and nothing leaves the server.

A typed "150 g" is taken as said. Every other amount ("a bowl", "2 eggs") is a usual portion,
returned with a range because that is what it is: an estimate the user confirms.

Pure: no I/O.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.services.search import normalize

D = Decimal


@dataclass(frozen=True)
class Everyday:
    """A food people name in plain words, with its usual amounts in grams."""

    product_id: int
    names: tuple[str, ...]
    portion: Decimal
    piece: Decimal | None = None
    slice: Decimal | None = None


@dataclass(frozen=True)
class Amount:
    grams: Decimal
    lower: Decimal | None = None  # None: the user gave a weight
    upper: Decimal | None = None
    ml: Decimal | None = None  # the volume the user gave

    @property
    def typed(self) -> bool:
        return self.lower is None or self.ml is not None


@dataclass(frozen=True)
class Phrase:
    """One food of the sentence. ``food`` is what is left once the amount is read."""

    text: str
    food: str
    amount: Amount
    match: Everyday | None


_NUMBERS = {
    "un": 1, "une": 1, "a": 1, "an": 1, "one": 1, "deux": 2, "two": 2, "trois": 3, "three": 3,
    "quatre": 4, "four": 4, "cinq": 5, "five": 5, "six": 6, "sept": 7, "seven": 7, "huit": 8,
    "eight": 8, "neuf": 9, "nine": 9, "dix": 10, "ten": 10, "douze": 12, "twelve": 12,
}
_SPLIT = re.compile(
    r"\s*(?:(?<!\d),|,(?!\d)|[;+\n&]|\b(?:et|and|avec|with|puis|then|plus|dans|in|on|sur)\b)\s*",
    re.IGNORECASE,
)
_LEAD = re.compile(
    r"^(?:(?:ce matin|ce midi|ce soir|hier|aujourd.hui|this morning|for (?:breakfast|lunch|dinner)"
    r"|au (?:petit.dejeuner|dejeuner|diner|gouter)|j.ai (?:mange|bu|pris)|i (?:had|ate|drank)"
    r"|mange|bu|pris|had|ate|mon|ma|mes|my|some|environ|about|petite?s? dej\w*)\s*:?\s+)+"
)
_TAIL = re.compile(
    r"\s+(?:ce matin|ce midi|ce soir|hier|this morning|for (?:breakfast|lunch|dinner)"
    r"|au (?:petit.dejeuner|dejeuner|diner|gouter))$"
)
_WITHOUT = re.compile(r"\b(?:sans|without|no)\s+(?:added\s+)?\w+(?:\s+(?:ajoutes?|added))?")
_METRIC = re.compile(r"\(?\b(\d+(?:[.,]\d+)?)\s*(kg|g|gr|grammes?|grams?|ml|cl|dl|l|litres?)\b\)?")
_COUNT = re.compile(r"^(\d+)\s*/\s*(\d+)\s*|^(\d+(?:[.,]\d+)?)\s*(?:x\s+)?")
_HALF = re.compile(r"^(?:(?:une?|a|la|the)\s+)?(?:demie?|half|moitie)(?:[ -]+(?:de |d.|of )?(?:une? |a |an |la |le |the )?|$)")
_SIZE = {
    "petit": D("0.75"), "petite": D("0.75"), "small": D("0.75"), "petits": D("0.75"),
    "petites": D("0.75"), "grand": D("1.25"), "grande": D("1.25"), "gros": D("1.25"),
    "grosse": D("1.25"), "big": D("1.25"), "large": D("1.25"), "grands": D("1.25"),
    "grandes": D("1.25"), "bon": D(1), "bonne": D(1), "belle": D(1),
}
_ARTICLE = re.compile(
    r"^(?:(?:du|de la|de l.|des|de|d.|la|le|les|l.|of)\s*(?<=[\s'’])\s*)+"
)
# Household measures. A number is grams (or ml); a word is read from the food itself.
_MEASURES: tuple[tuple[str, Decimal | str], ...] = (
    (r"(?:cuill?eres?|cuill?ers?) a soupe|c\.? ?(?:a\.? ?)?s\.?|tbsps?|tablespoons?", D(15)),
    (r"(?:cuill?eres?|cuill?ers?) a cafe|c\.? ?(?:a\.? ?)?c\.?|tsps?|teaspoons?", D(5)),
    (r"cuill?eres?|cuill?ers?|spoons?|spoonfuls?", D(15)),
    (r"poignees?|handfuls?", D(30)),
    (r"canettes?", D(330)),
    (r"tranches?|slices?|rondelles?|tartines?", "slice"),
    (r"verres?|glass(?:es)?|tasses?|mugs?|cups?", "glass"),
    (r"morceaux?|pieces?|parts?|pots?|tubs?|carres?|squares?", "piece"),
    ((r"bols?|bowls?|assiettes?|plates?|portions?|servings?|barquettes?|sachets?|paquets?|packs?"
     r"|boites?|cans?|tins?"), "portion"),
)
_MEASURE_RES = [(re.compile(rf"^(?:{p})(?=\s|$)\s*"), v) for p, v in _MEASURES]
def _fold(word: str) -> str:
    """Singular and plural read the same ("œufs", "gâteaux", "cherries", "tomatoes")."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word[-1] in "sx" and not word.endswith("ss"):
        word = word[:-1]
    return word[:-1] if word.endswith(("che", "oe")) else word


# Words that do not change which food it is.
_NEUTRAL = {_fold(w) for w in (
    "nature", "maison", "frais", "fraiche", "fraiches", "bio", "organic", "fresh", "homemade",
    "cuit", "cuite", "cuits", "cuites", "cooked", "vapeur", "steamed", "chaud", "chaude", "hot",
    "froid", "froide", "cold", "plain", "de", "du", "des", "la", "le", "les", "au", "aux", "a",
    "l", "d", "of", "grille", "grillee", "grilles", "grillees", "grilled", "entier",
)}


def _words(text: str) -> tuple[str, ...]:
    return tuple(_fold(w) for w in re.findall(r"[a-z0-9%]+", normalize(text)))


class Lexicon:
    """Everyday foods by name. Names are looked up whole, then inside a longer text."""

    def __init__(self, foods: Iterable[Everyday]) -> None:
        self._by_words: dict[tuple[str, ...], Everyday] = {}
        for food in foods:
            for name in food.names:
                self._by_words.setdefault(_words(name), food)

    def exact(self, text: str) -> Everyday | None:
        return self._by_words.get(_words(text))

    def find(self, text: str) -> Everyday | None:
        """The food, if every word that matters is in its name; None rather than a guess."""
        for words in (_words(text), _words(_WITHOUT.sub(" ", text))):
            for size in range(len(words), 0, -1):
                for i in range(len(words) - size + 1):
                    hit = self._by_words.get(words[i:i + size])
                    if hit and all(w in _NEUTRAL for w in words[:i] + words[i + size:]):
                        return hit
        return None

    def cover(self, text: str) -> list[Everyday]:
        """Several known foods that together use every word that matters ("pâtes au pesto")."""
        words, i, out = _words(text), 0, []
        while i < len(words):
            size = next((n for n in range(len(words) - i, 0, -1)
                         if words[i:i + n] in self._by_words), 0)
            if size:
                out.append(self._by_words[words[i:i + size]])
            elif words[i] not in _NEUTRAL:
                return []
            i += size or 1
        return out if len(out) > 1 else []


def _round(x: Decimal) -> Decimal:
    step = D(1) if x < 20 else D(5)
    return max((x / step).quantize(D(1), ROUND_HALF_UP) * step, D(1))


def _estimate(grams: Decimal, spread: Decimal) -> Amount:
    return Amount(_round(grams), _round(grams * (1 - spread)), _round(grams * (1 + spread)))


def usual(food: Everyday) -> Amount:
    return _estimate(food.portion, D("0.25"))


def _decimal(text: str) -> Decimal:
    return D(text.replace(",", "."))


def _metric(value: Decimal, unit: str) -> Amount:
    if unit in ("kg", "g", "gr") or unit.startswith("gram"):
        return Amount(value * 1000 if unit == "kg" else value)
    ml = value * {"ml": 1, "cl": 10, "dl": 100}.get(unit, 1000)
    # The food table is per 100 g. 1 ml is 0.92 g (oil) to 1.03 g (milk).
    return Amount(ml, ml * D("0.92"), ml * D("1.03"), ml)


def _usual(food: Everyday | None, kind: str) -> Decimal:
    if food is None:
        return {"slice": D(30), "glass": D(200)}.get(kind, D(100))
    if kind == "slice":
        return food.slice or food.piece or food.portion
    if kind == "piece":
        return food.piece or food.slice or food.portion
    return min(food.portion, D(200)) if kind == "glass" else food.portion


def _read(text: str, lexicon: Lexicon) -> Phrase | None:
    rest = _TAIL.sub("", _LEAD.sub("", normalize(text))).strip(" .!-:")
    if not rest:
        return None
    metric = _METRIC.search(rest)
    if metric:
        food_text = _ARTICLE.sub("", f"{rest[:metric.start()]} {rest[metric.end():]}".strip())
        food_text = " ".join(food_text.split())
        amount = _metric(_decimal(metric.group(1)), metric.group(2))
        return Phrase(text, food_text, amount, lexicon.find(food_text)) if food_text else None

    count: Decimal | None = None
    factor = D(1)
    if half := _HALF.match(rest):
        count, rest = D("0.5"), rest[half.end():]
    elif number := _COUNT.match(rest):
        top, bottom, plain = number.groups()
        if bottom and D(bottom):
            count, rest = D(top) / D(bottom), rest[number.end():]
        elif plain:
            count, rest = _decimal(plain), rest[number.end():]
    else:
        first, _, after = rest.partition(" ")
        if first in _NUMBERS and after:
            count, rest = D(_NUMBERS[first]), after
    if lexicon.exact(rest) is None:
        first, _, after = rest.partition(" ")
        if first in _SIZE and after:
            factor, rest = _SIZE[first], after

    if lexicon.exact(rest) is None:
        for pattern, kind in _MEASURE_RES:
            if (m := pattern.match(rest)) and rest[m.end():]:
                food_text = _ARTICLE.sub("", rest[m.end():])
                food = lexicon.find(food_text)
                # Oil and butter weigh less per spoon than the 15 ml the spoon holds.
                each, spread = (
                    (kind, D("0.3")) if isinstance(kind, Decimal)
                    else (_usual(food, kind), D("0.25"))
                )
                return Phrase(
                    text, food_text, _estimate(each * (count or D(1)) * factor, spread), food
                )
    food_text = _ARTICLE.sub("", rest)
    food = lexicon.find(food_text)
    if count is not None and food is not None and food.piece:
        amount = _estimate(food.piece * count * factor, D("0.15"))
    else:
        amount = _estimate(_usual(food, "portion") * (count or D(1)) * factor, D("0.25"))
    return Phrase(text, food_text, amount, food) if food_text else None


def read_sentence(text: str, lexicon: Lexicon) -> list[Phrase]:
    """The foods of a sentence, in order."""
    # Without its accent, "pâté" would read as "pâtes".
    text = re.sub(r"p[âa]tés?\b", "terrine", text, flags=re.IGNORECASE)
    parts = (p.strip() for p in _SPLIT.split(text.replace("\n", ";")))
    return [p for part in parts if part and (p := _read(part, lexicon))]
