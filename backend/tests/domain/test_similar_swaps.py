from decimal import Decimal

from app.domain.quantity import Unit
from app.domain.swaps import Product, find_similar
from app.domain.values import Nutrient as N
from app.domain.values import Range

D = Decimal


def prod(pid, name, brand="A", unit=Unit.G, store=False, sugars="30", salt="0.5", sat="2", kcal="380"):
    raw = {N.SUGARS: sugars, N.SALT: salt, N.SATURATED_FAT: sat, N.ENERGY_KCAL: kcal}
    return Product(pid, name, brand, unit, {
        n: None if v is None else Range.point(D(v)) for n, v in raw.items()}, store)


TARGET = prod(1, "Muesli croustillant chocolat", "Kellogg's")


def ids(*candidates, nutrient=N.SUGARS, target=TARGET):
    return [p.product_id for p in find_similar(target, [target, *candidates], nutrient)]


def test_another_brand_with_less_sugar_is_offered():
    assert ids(prod(2, "Muesli croustillant aux noix", "Marque B", sugars="12")) == [2]
    assert ids(prod(2, "Muesli croustillant", "Marque B", sugars="25")) == []  # only 17% less


def test_nothing_else_may_get_worse():
    assert ids(prod(2, "Muesli chocolat", sugars="12", salt="1.5")) == []
    assert ids(prod(2, "Muesli chocolat", sugars="12", sat="9")) == []
    assert ids(prod(2, "Muesli chocolat", sugars="12", kcal="480")) == []


def test_unknown_is_a_reason_not_to_offer():
    assert ids(prod(2, "Muesli chocolat", sugars=None)) == []
    assert ids(prod(2, "Muesli chocolat", sugars="12", salt=None)) == []


def test_an_empty_field_typed_as_zero_is_not_a_swap():
    assert ids(prod(2, "Muesli chocolat", sugars="0")) == []
    assert ids(prod(2, "Muesli chocolat sans sucres", sugars="0")) == [2]


def test_names_must_share_a_word_that_is_not_the_brand():
    assert ids(prod(2, "Galettes de riz", sugars="1")) == []
    target = prod(1, "Danone fraise", "Danone")
    assert ids(prod(2, "Danone vanille", "Danone", sugars="5"), target=target) == []


def test_closest_name_first_then_the_usual_store():
    got = ids(
        prod(2, "Muesli fruits", "B", sugars="5"),
        prod(3, "Muesli croustillant chocolat", "C", sugars="15"),
        prod(4, "Muesli croustillant chocolat", "D", sugars="16", store=True),
        prod(5, "Muesli croustillant chocolat", "D", sugars="16", store=True),  # other size
    )
    assert got == [4, 3, 2]


def test_units_never_mix():
    assert ids(prod(2, "Muesli chocolat", unit=Unit.ML, sugars="5")) == []
