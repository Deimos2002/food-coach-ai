"""Typed sentences become foods with amounts (labelled set: tests/data/phrases_labelled.csv)."""

import csv
from decimal import Decimal
from pathlib import Path

import pytest

from app.domain.phrase import Everyday, Lexicon, read_sentence

ROOT = Path(__file__).parents[2]


def everyday_rows() -> list[Everyday]:
    with open(ROOT / "catalogue_data/everyday_foods.csv", encoding="utf-8", newline="") as f:
        return [
            Everyday(
                int(r["alim_code"]), (*r["fr"].split("|"), *r["en"].split("|")),
                Decimal(r["portion_g"]),
                Decimal(r["piece_g"]) if r["piece_g"] else None,
                Decimal(r["slice_g"]) if r["slice_g"] else None,
            )
            for r in csv.DictReader(f)
        ]


LEXICON = Lexicon(everyday_rows())


def labelled(which: str) -> list[tuple[str, list[str]]]:
    with open(ROOT / "tests/data/phrases_labelled.csv", encoding="utf-8", newline="") as f:
        return [(r["phrase"], r["expected"].split("|")) for r in csv.DictReader(f)
                if r["set"] == which]


def right(phrase: str, expected: list[str]) -> list[bool]:
    """One verdict per expected food: the right food, with a plausible amount."""
    got = read_sentence(phrase, LEXICON)
    if len(got) != len(expected):
        return [False] * len(expected)
    out = []
    for p, want in zip(got, expected, strict=True):
        if want == "search" or want.startswith("dish:"):
            out.append(p.match is None)  # handed to the search box or the dish list
            continue
        code, low_high = want.split(":")
        low, high = map(Decimal, low_high.split("-"))
        out.append(p.match is not None and p.match.product_id == int(code)
                   and low <= p.amount.grams <= high)
    return out


@pytest.mark.parametrize(("which", "floor"), [("tune", 0.97), ("unseen", 0.90)])
def test_labelled_phrases(which, floor):
    cases = labelled(which)
    marks = [m for phrase, expected in cases for m in right(phrase, expected)]
    wrong = [phrase for phrase, expected in cases if not all(right(phrase, expected))]
    assert sum(marks) / len(marks) >= floor, wrong


def one(text: str):
    (p,) = read_sentence(text, LEXICON)
    return p


def test_a_typed_weight_is_taken_as_said_and_a_bowl_is_a_range():
    said, bowl = one("150 g de riz"), one("un bol de riz")
    assert (said.amount.grams, said.amount.lower, said.amount.upper) == (150, None, None)
    assert bowl.amount.lower < bowl.amount.grams < bowl.amount.upper


def test_millilitres_become_a_range_of_grams():
    p = one("25 cl de lait")
    assert (p.amount.grams, p.amount.lower, p.amount.upper) == (250, 230, Decimal("257.5"))


@pytest.mark.parametrize("text", ["du pâté", "du paté de campagne", "sauce mystère", "un sandwich au thon"])
def test_an_unsure_food_is_not_guessed(text):
    assert one(text).match is None


@pytest.mark.parametrize("text", ["", "  ", ",,", "et", "123", "1/0 pomme", "un", "sans sucre", "½"])
def test_odd_input_never_fails(text):
    read_sentence(text, LEXICON)


def test_sugar_free_cola_is_not_cola():
    assert one("un coca sans sucre").match.product_id == 18060


def test_two_known_foods_in_one_phrase_are_offered_together():
    assert [f.product_id for f in LEXICON.cover("pâtes au pesto")] == [9811, 11179]
    assert LEXICON.cover("yaourt danone") == [] == LEXICON.cover("riz")
