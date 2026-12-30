"""Allergy checks on plain foods and on ingredients lists: nothing passes for want of a word."""

from pathlib import Path

import openpyxl
import pytest

from app.domain.food_groups import FoodGroup as G
from app.domain.food_groups import classify_ciqual
from app.domain.food_rules import ALLERGENS, Food, Rules, check

TABLE = Path(__file__).parents[2] / "catalogue_data" / "ciqual_2025_en.xlsx"


def verdict(tag, food):
    return check(food, Rules(allergens=frozenset({tag})))


def listed(ingredients):
    return Food("Plat", None, packaged=True, ingredients=ingredients)


@pytest.mark.parametrize("name", [
    "Coquille Saint-Jacques, noix et corail, cuite", "Moule, bouillie/cuite à l'eau",
    "Bulot ou buccin, cuit", "Clam, praire ou palourde, cru", "Coque, cuite", "Poulpe, cru",
    "Calmar ou calamar ou encornet, à la romaine (beignet), préemballé", "Escargot, cru",
    "Huître creuse, crue", "Seiche, crue", "Bulot ou buccin, cru", "Ormeau, cru",
    "Pecten d'Amérique ou peigne du Canada, noix, crue", "Bigorneau, cuit",
    "Pétoncle ou peigne du Pérou, noix, crue", "Moules à la sauce catalane ou escabèche (tomate)",
    "Whelk, cooked", "Cockle, cooked", "Abalone or ormer or sea ear, raw", "Winkle, raw", "Cuttlefish, raw",
])
def test_every_mollusc_of_the_table_is_refused(name):
    assert verdict("molluscs", Food(name, G.FISH)).status == "avoid"


def test_an_oyster_mushroom_is_not_an_oyster():
    for name in ("Champignon, pleurote, crue / Oyster mushroom, raw", "Pleurote en huître"):
        assert verdict("molluscs", Food(name, G.FRUIT_VEG)).status == "ok"
    assert verdict("molluscs", Food("Oyster, raw", G.FISH)).status == "avoid"


@pytest.mark.parametrize(("tag", "words"), [
    ("gluten", "farine de blé|wheat flour|malt d'orge|seitan|chapelure|flocons d'avoine|épeautre|sauce soja"),
    ("crustaceans", "crevettes|écrevisses|langoustines|prawns|scampi|tourteau|fruits de mer"),
    ("eggs", "blanc d'oeuf|jaune d'œuf|egg white|mayonnaise|meringue"),
    ("fish", "riz, lieu noir|rice, haddock|églefin|merlan|sauce nuoc-mâm|cod|sole|worcestershire sauce|anchois"),
    ("peanuts", "arachides|cacahouètes|beurre de cacahuète|groundnut oil"),
    ("soybeans", "lécithine de soja|tofu|edamame|soy protein|miso"),
    ("milk", "lactosérum|caséinate de sodium|crème|beurre|poudre de lait|whey|gruyère|petit-lait"),
    ("nuts", "amandes|noix de cajou|noix|hazelnuts|praliné|pâte d'amande|noix de pécan|pistaches"),
    ("celery", "céleri-rave|celery seed"),
    ("mustard", "graines de moutarde|mustard flour"),
    ("sesame-seeds", "graines de sésame|tahini|houmous"),
    ("sulphur-dioxide-and-sulphites", "métabisulfite de sodium|E220|anhydride sulfureux|sulphites"),
    ("lupin", "farine de lupin|lupin flour"),
    ("molluscs", "encornet|sauce d'huître|oyster sauce|seiche|palourdes|coques|mussels"),
])
def test_an_ingredient_is_recognised_in_both_languages(tag, words):
    for word in words.split("|"):
        assert verdict(tag, listed(f"eau, {word}, sel")).status == "avoid", word


@pytest.mark.parametrize(("tag", "ingredients"), [
    ("milk", "lait de coco, eau"), ("milk", "beurre de cacao, sucre"), ("milk", "almond milk, salt"),
    ("milk", "peanut butter, sugar"), ("gluten", "farine de riz, sel"), ("gluten", "rice flour, salt"),
    ("gluten", "farine de pois chiche"), ("nuts", "noix de coco râpée"), ("nuts", "noix de muscade"),
    ("nuts", "pommes noisettes"), ("molluscs", "fruits à coque, sucre"), ("molluscs", "oeufs à la coque"),
    ("eggs", "oeufs de lompe, sel"), ("fish", "farine de blé, au lieu du sel"),
])
def test_a_misleading_word_is_no_false_alarm(tag, ingredients):
    assert verdict(tag, listed(ingredients)).status == "ok"


@pytest.mark.parametrize(("tag", "name", "group", "status"), [
    ("gluten", "Rusk", G.STARCH, "avoid"), ("gluten", "Pizza dough, prepacked, raw", G.STARCH, "avoid"),
    ("gluten", "Corn flakes, plain", G.STARCH, "unsure"),  # often made with barley malt
    ("gluten", "Rice, white, cooked", G.STARCH, "ok"), ("gluten", "Pasta, dry, gluten-free", G.STARCH, "unsure"),
    ("molluscs", "Cod, raw", G.FISH, "ok"), ("molluscs", "Some new sea creature, raw", G.FISH, "unsure"),
    ("molluscs", "Seafood, cooked, frozen", G.FISH, "avoid"), ("fish", "Seafood, cooked, frozen", G.FISH, "unsure"),
    ("fish", "European bass, raw", G.FISH, "avoid"), ("fish", "Shrimp or prawn, raw", G.FISH, "ok"),
    ("milk", "Mashed potatoes (average)", G.STARCH, "unsure"), ("celery", "Lentil, seasoned, canned", G.PULSES, "unsure"),
    ("sulphur-dioxide-and-sulphites", "Apricot, dried", G.FRUIT_VEG, "unsure"), ("eggs", "Rusk", G.STARCH, "unsure"),
    ("milk", "Apple, raw", G.FRUIT_VEG, "ok"),
])
def test_a_plain_food_passes_only_when_its_name_excludes_the_allergen(tag, name, group, status):
    assert verdict(tag, Food(name, group)).status == status


def test_the_whole_food_table():
    """No seafood, cereal product or dairy food of the 3,484 passes without a reason."""
    rows = list(openpyxl.load_workbook(TABLE, read_only=True).worksheets[0].iter_rows(values_only=True))[1:]
    foods = [Food(r[7], classify_ciqual(str(r[0]), str(r[1]), str(r[2]), r[7])) for r in rows if r[7]]
    assert len(foods) > 3400

    def passing(tag, *groups):
        return [f.name for f in foods if f.group in groups and verdict(tag, f).status == "ok"]

    assert passing("fish", G.OILY_FISH) == passing("milk", G.DAIRY) == passing("eggs", G.EGGS) == []
    for name in passing("molluscs", G.FISH, G.OILY_FISH):
        assert verdict("fish", Food(name, G.FISH)).status == "avoid" or \
            verdict("crustaceans", Food(name, G.FISH)).status == "avoid", name
    grains = ("rice", "maize", "millet", "quinoa", "potato", "buckwheat", "soy", "cassava", "chick pea", "chestnut",
              "amaranth", "sorghum", "tapioca", "taro", "yam", "plantain", "artichoke")
    for name in passing("gluten", G.STARCH, G.WHOLEGRAIN):
        assert any(g in name.lower() for g in grains), name
    assert set(ALLERGENS) == {t for t in ALLERGENS if any(verdict(t, f).status == "avoid" for f in foods)} | {
        "sulphur-dioxide-and-sulphites"}  # the table never names an additive
