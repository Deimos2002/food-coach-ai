import pytest

from app.domain.shops import asked, shops_of


@pytest.mark.parametrize(("brand", "stores", "shops"), [
    ("lidl, maitre jean pierre", "", ["lidl"]),
    ("milbona", "", ["lidl"]),
    ("harrys", "carrefour market, magasins u", ["carrefour", "super u"]),
    ("u", "", ["super u"]),
    ("u bio", "", ["super u"]),
    ("marque repere", "", ["leclerc"]),
    ("harrys", "", []),
    ("domaine picard", "", []),  # a wine maker
    ("menu u", "", []),
])
def test_the_shops_that_sell_a_product(brand, stores, shops):
    assert shops_of(brand, stores) == shops


@pytest.mark.parametrize(("query", "shop", "food"), [
    ("croissant lidl", "lidl", "croissant"),
    ("lidl croissant", "lidl", "croissant"),
    ("croissant de chez lidl", "lidl", "croissant"),
    ("pizza hyper u", "super u", "pizza"),
    ("jambon intermarche", "intermarche", "jambon"),
    ("lidl", "lidl", ""),
    ("croissant", None, "croissant"),
    ("the vert", None, "the vert"),
])
def test_the_shop_a_search_names(query, shop, food):
    assert asked(query) == (shop, food)
