from decimal import Decimal

import pytest

from app.domain.food_groups import FoodGroup as G
from app.domain.food_rules import ALLERGENS, Food, Rules, check, check_all

HALAL = Rules(halal=True, no_pork=True, no_alcohol=True)


def packaged(name, ingredients=None, group=None, **kw):
    return Food(name, group, packaged=True, ingredients=ingredients, **kw)


@pytest.mark.parametrize(("food", "status"), [
    # Pork, said plainly or hidden in the ingredients.
    (Food("Pork, shoulder, cooked", G.RED_MEAT), "avoid"),
    (Food("Cured ham", G.PROCESSED_MEAT), "avoid"),
    (Food("Omelette with lardoons, homemade", G.EGGS), "avoid"),
    (Food("Wild boar, raw", G.RED_MEAT), "avoid"),
    (Food("Blood, beef, raw", G.RED_MEAT), "avoid"),
    (Food("Blood orange juice, pure juice", G.JUICE), "ok"),
    (packaged("Quenelles", "Eau, farine de blé, couenne de porc"), "avoid"),
    (packaged("Bonbons", "sucre, gélatine de porc"), "avoid"),
    (packaged("Pâtes carbonara", "pâtes, crème, lardons fumés"), "avoid"),
    # Same words, but the pork is not there.
    (packaged("Bacon de dinde halal", "dinde 90%, sel", labels=frozenset({"en:halal"})), "ok"),
    (packaged("Soupe de légumes sans porc", "eau, carottes, sel"), "ok"),
    (packaged("Saucisses végétales", "eau, protéines de pois, sel"), "ok"),
    # Meat without a halal label is not proven.
    (packaged("Blanc de poulet", "poulet 95%, sel", G.PROCESSED_MEAT), "unsure"),
    (packaged("Lasagnes", "pâtes, viande de boeuf, tomates"), "unsure"),
    # Gelatine and carmine without an origin.
    (packaged("Mousse au chocolat", "lait, sucre, gélatine"), "unsure"),
    (packaged("Yaourt fraise", "lait, sucre, colorant: E120"), "unsure"),
    (packaged("Yaourt fraise", "lait, sucre, gélatine de poisson"), "ok"),
    # Alcohol, and vinegar, which is not.
    (Food("Wine, red", G.ALCOHOL), "avoid"),
    (packaged("Boeuf bourguignon", "boeuf, vin rouge, carottes"), "avoid"),
    (packaged("Vinaigrette", "huile de colza, vinaigre de vin, sel"), "ok"),
    (packaged("Moutarde", "graines de moutarde, vinaigre de cidre, sel"), "ok"),
    (packaged("Truffes", "cacao, sucre", alcohol=Decimal("1.2")), "avoid"),
    # Plain foods from the French table are their name.
    (Food("Lentil, cooked", G.PULSES), "ok"),
    (Food("Raisin, dried", G.FRUIT_VEG), "ok"),
    (Food("Lasagna, prepacked", G.DISH), "unsure"),
    # Nothing known: never "ok".
    (packaged("Mystery bar"), "unsure"),
    (Food("Mum's pie"), "unsure"),
])
def test_halal_pork_alcohol(food, status):
    assert check(food, HALAL).status == status, check(food, HALAL)


def test_generic_meat_is_ok_with_a_note_to_buy_halal():
    v = check(Food("Chicken, breast, without skin, raw", G.POULTRY), HALAL)
    assert v.status == "ok"
    assert v.notes == ("choose halal meat",)


def test_no_rules_means_everything_is_ok():
    assert check(Food("Cured ham", G.PROCESSED_MEAT), Rules()).status == "ok"


@pytest.mark.parametrize(("tag", "food", "status"), [
    ("milk", Food("Yogurt, plain", G.DAIRY), "avoid"),
    ("milk", packaged("Biscuit", "farine, sucre", allergens=frozenset({"en:milk"})), "avoid"),
    ("milk", packaged("Biscuit", "farine, beurre, sucre"), "avoid"),
    ("milk", packaged("Chocolat noir", "pâte de cacao, beurre de cacao, sucre"), "ok"),
    ("nuts", packaged("Biscuit", "farine, sucre", traces=frozenset({"en:nuts"})), "avoid"),
    ("gluten", Food("Bread, wholemeal", G.WHOLEGRAIN), "avoid"),
    ("gluten", packaged("Galettes de riz", "riz, sel"), "ok"),
    ("peanuts", packaged("Mystery bar"), "unsure"),
    ("fish", Food("Salmon, raw, farmed", G.OILY_FISH), "avoid"),
    ("eggs", Food("Rice, cooked", G.STARCH), "ok"),
])
def test_allergens(tag, food, status):
    v = check(food, Rules(allergens=frozenset({tag})))
    assert v.status == status, v


def test_all_fourteen_eu_allergens_are_offered():
    assert len(ALLERGENS) == 14


def test_an_ok_verdict_for_an_allergy_still_says_to_read_the_label():
    v = check(packaged("Galettes de riz", "riz, sel"), Rules(allergens=frozenset({"gluten"})))
    assert v.notes == ("read the label: recipes change",)


def test_a_dish_is_as_good_as_its_worst_ingredient():
    dish = [Food("Lentil, cooked", G.PULSES), Food("Wine, red", G.ALCOHOL)]
    v = check_all(dish, HALAL)
    assert v.status == "avoid"
    assert v.reasons == ("Wine, red: contains alcohol",)
    assert check_all([Food("Lentil, cooked", G.PULSES)], HALAL).status == "ok"


@pytest.mark.parametrize(("name", "group", "alcohol", "status"), [
    ("Garlic, raw", G.OTHER, None, "ok"),
    ("Honey", G.SWEET, None, "ok"),
    ("Olive verte / Olive, green, in brine", G.OTHER, None, "ok"),
    ("Olive, green, stuffed (anchovy, sweet peppers)", G.OTHER, None, "unsure"),
    ("Broth or stock, beef, dehydrated", G.OTHER, None, "unsure"),
    ("Bread (average)", G.STARCH, "0.012", "ok"),  # what fermentation leaves
    ("Sandwich loaf, prepacked", G.STARCH, "0.2", "avoid"),  # added as a preservative
])
def test_basics_and_alcohol_traces(name, group, alcohol, status):
    food = Food(name, group, alcohol=None if alcohol is None else Decimal(alcohol))
    assert check(food, Rules(halal=True, no_pork=True, no_alcohol=True)).status == status
