import csv
from decimal import Decimal
from pathlib import Path

import pytest

from app.domain.food_groups import (
    FoodGroup as G,
)
from app.domain.food_groups import (
    classify_ciqual,
    classify_packaged,
    countable_sugars,
    is_light_drink,
    milk_sugar,
)
from app.domain.values import Range

D = Decimal
LABELLED = Path(__file__).parents[1] / "data" / "food_groups_labelled.csv"


def rng(lo, hi=None):
    return Range(D(lo), D(hi if hi is not None else lo))


@pytest.mark.parametrize(("codes", "name", "sugars", "group"), [
    (("02", "0204", "020401"), "Apricot, pitted, raw", None, G.FRUIT_VEG),
    (("02", "0203", "020301"), "Legume, cooked (average)", None, G.PULSES),
    (("02", "0205", "000000"), "Almond, with peel, no added salt", None, G.NUTS),
    (("02", "0205", "000000"), "Peanut, grilled, salted", None, G.SNACK),
    (("03", "0302", "030201"), "Bread, wholemeal", None, G.WHOLEGRAIN),
    (("03", "0302", "030201"), "Bread, French bread, baguette", None, G.STARCH),
    (("04", "0406", "000000"), "Salmon, raw, farmed", None, G.OILY_FISH),
    (("04", "0405", "000000"), "Cod, baked", None, G.FISH),
    (("04", "0401", "040103"), "Chicken, leg, meat and skin", None, G.POULTRY),
    (("04", "0401", "040101"), "Beef, rib steak, grilled", None, G.RED_MEAT),
    (("04", "0403", "040301"), "Cooked ham, from poultry", None, G.PROCESSED_MEAT),
    (("05", "0502", "050201"), "Yogurt, plain", D("4"), G.DAIRY),
    (("06", "0602", "060203"), "Cola, with sugar", D("10.6"), G.SUGARY_DRINK),
    (("06", "0602", "060203"), "Cola, with artificial sweetener", D("0"), G.DRINK),
    (("06", "0603", "060301"), "Wine, red", None, G.ALCOHOL),
    (("01", "0103", "010307"), "Lasagna", None, G.DISH),
    (("00", "0000", "000000"), "Dessert (average)", None, None),
])
def test_ciqual_codes(codes, name, sugars, group):
    assert classify_ciqual(*codes, name, sugars) is group


def test_packaged_accuracy_on_hand_labelled_products():
    rows = list(csv.DictReader(LABELLED.open(encoding="utf-8")))
    judged = right = 0
    for r in rows:
        sugars = D(r["sugars_100g"]) if r["sugars_100g"] else None
        got = classify_packaged(r["category"], r["name"], sugars)
        if got is not None and r["group"]:
            judged += 1
            right += got.value == r["group"]
    assert len(rows) == 320
    assert judged >= 270  # "can't tell" is allowed, but must stay the exception
    assert right / judged >= 0.93


def test_open_food_facts_own_group_wins_over_the_name():
    assert classify_packaged(None, "Nutella", D("56"), "Sweets") is G.SWEET
    assert classify_packaged(None, "Le bon", None, "Fish and seafood") is G.FISH
    assert classify_packaged(None, "Saumon fumé", None, "Fish and seafood") is G.OILY_FISH
    assert classify_packaged(None, "Mystère", None, "unknown") is None


def test_a_word_inside_another_word_does_not_count():
    assert classify_packaged("Onions", "Oignons semoule") is G.FRUIT_VEG  # not "moule"
    assert classify_packaged(None, "Shaker 700 ml") is None  # not "hake"
    assert classify_packaged(None, "Volvic fraise", D("4.9")) is not G.FRUIT_VEG


def test_milk_sugar_does_not_count_and_is_never_overstated():
    # 250 g of plain yogurt, 4 g of sugar per 100 g: all of it may be lactose.
    assert countable_sugars(rng("10"), rng("250"), milk_sugar(G.DAIRY)) == rng("0", "10")
    # Measured by Ciqual: 3.9 g of lactose and galactose per 100 g.
    assert countable_sugars(rng("10"), rng("250"), rng("3.9")) == rng("0.25")
    # Fruit has none, so its sugar counts in full (ANSES counts fruit).
    assert countable_sugars(rng("20"), rng("200"), milk_sugar(G.FRUIT_VEG)) == rng("20")
    # Unknown food: the lower bound never overstates, the upper bound never hides.
    assert countable_sugars(rng("30"), rng("100"), milk_sugar(None)) == rng("24", "30")
    # A trace has no upper end; it stays open.
    assert countable_sugars(Range(D(0), None), rng("100"), milk_sugar(None)).upper is None


@pytest.mark.parametrize("category,name,sugars,group", [
    ("Cashew nuts", "Noix de cajou", None, G.NUTS),
    (None, "Noix de St Jacques sans corail", None, G.FISH),
    ("Frozen pommes noisettes", "Pommes noisettes", None, G.STARCH),
    ("Grated coconut", "Noix de coco râpée", None, G.OTHER),
    ("fr:confitures-de-noix-de-coco", "Noix de coco au chaudron", None, G.SWEET),
    ("Financiers", "Financiers amandes", None, G.SWEET),
    ("Almond-based drinks", "Amande", None, G.OTHER),
    ("Orange soft drinks", "Soda", Decimal(9), G.SUGARY_DRINK),
])
def test_a_nut_or_fruit_in_the_name_is_not_always_one_to_eat(category, name, sugars, group):
    assert classify_packaged(category, name, sugars) is group


@pytest.mark.parametrize("name", ["Tahini (sesame paste)", "Coconut, pulp, fresh", "Chestnut, raw"])
def test_seeds_coconut_and_chestnuts_do_not_fill_the_daily_nuts(name):
    assert classify_ciqual("02", "0205", "000000", name) is G.OTHER


@pytest.mark.parametrize(("name", "group", "unknown"), [
    ("Lait écrémé en poudre", G.DAIRY, True), ("Lait concentré sucré", G.SWEET, True),
    ("Whey protein vanille", None, True), ("Milk, skimmed, powder", G.DAIRY, True),
    ("Lait demi-écrémé", G.DAIRY, False), ("Sucre en poudre", G.SWEET, False), ("Raisin, dried", G.FRUIT_VEG, False),
])
def test_dry_and_condensed_milk_hold_an_unknown_share_of_milk_sugar(name, group, unknown):
    share = milk_sugar(group, name)
    assert (share.upper is None) is unknown
    if unknown:  # 52 g of sugars: none, some or all of them count
        assert countable_sugars(rng("52"), rng("100"), share) == rng("0", "52")


@pytest.mark.parametrize(("name", "light"), [
    ("Coca-Cola Zero", True), ("Pepsi Max", True), ("Thé glacé pêche zéro", True), ("Limonade sans sucres", True),
    ("Cola, without added sugars and with sweetener(s)", True), ("Red Bull Sugarfree", True),
    ("Eau minérale", False), ("Thé vert sans sucre", False), ("Café sans sucres ajoutés", False),
    ("Boisson soja sans sucres", False), ("Bière zéro alcool", False), ("Tea, brewed, no added sugars", False),
])
def test_light_sodas_are_told_from_water_tea_and_coffee(name, light):
    assert is_light_drink(name) is light
