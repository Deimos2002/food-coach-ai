from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.domain.plate import PlateFood, plate, short_name
from app.domain.values import Range

D = Decimal


def food(name, group, grams, upper=None, unit="g", fresh=False):
    lower = D(grams)
    return PlateFood(name, group, Range(lower, D(upper) if upper else lower), unit, fresh)


def names(p):
    return [(s.name, s.family) for s in p.slices]


def test_a_slice_is_a_food_and_its_share_is_its_weight():
    p = plate([food("Rice, white, cooked", G.STARCH, 100), food("Apple, raw", G.FRUIT_VEG, 300)])
    assert names(p) == [("Apple", "veg"), ("Rice", "rest")]
    assert [s.share for s in p.slices] == [D("0.75"), D("0.25")]


def test_the_same_food_twice_is_one_slice():
    p = plate([food("Onion, raw", G.FRUIT_VEG, 60), food("Onion, cooked", G.FRUIT_VEG, 40)])
    assert [(s.name, s.grams) for s in p.slices] == [("Onion", Range.point(D(100)))]


def test_small_foods_of_a_colour_share_one_slice():
    p = plate([
        food("Lentil, boiled", G.PULSES, 900), food("Garlic", G.OTHER, 5),
        food("Olive oil", G.FAT, 10), food("Carrot", G.FRUIT_VEG, 20),
    ])
    # A colour with a single small food keeps its name: nothing to put together.
    assert [(s.name, s.family, s.foods) for s in p.slices] == [
        ("Carrot", "veg", 1), ("Lentil", "seed", 1), (None, "rest", 2)]


def test_colours_follow_the_food_guide_and_come_in_a_fixed_order():
    p = plate([
        food("Mystery", None, 100), food("Ham", G.PROCESSED_MEAT, 100), food("Cake", G.SWEET, 100),
        food("Cod", G.FISH, 100), food("Walnut", G.NUTS, 100), food("Kiwi", G.FRUIT_VEG, 100),
    ])
    assert names(p) == [("Kiwi", "veg"), ("Walnut", "seed"), ("Cod", "fish"), ("Ham", "limit"),
                        ("Cake", "limit"), ("Mystery", "rest")]


def test_drinks_milk_and_broth_stay_off_the_plate():
    p = plate([
        food("Orange juice", G.JUICE, 200), food("Milk, semi-skimmed", G.DAIRY, 200),
        food("Lait demi-écrémé", G.DAIRY, 200), food("Semi-skimmed milk", G.DAIRY, 200),
        food("Broth or stock, beef", G.DISH, 250), food("Gazpacho", G.DISH, 250, unit="ml"),
        food("Yogurt or fermented milk, plain", G.DAIRY, 125), food("Milk chocolate", G.SWEET, 20),
    ])
    assert names(p) == [("Milk chocolate", "limit"), ("Yogurt", "rest")]


def test_a_weight_range_is_drawn_at_its_middle_and_kept():
    p = plate([food("Rice", G.STARCH, 150, 210), food("Cod", G.FISH, 180)])
    rice = p.slices[1]
    assert (rice.share, rice.grams) == (D("0.5"), Range(D(150), D(210)))


def test_an_idea_comes_after_what_was_eaten():
    p = plate([food("Spinach", G.FRUIT_VEG, 100, fresh=True), food("Rice", G.STARCH, 100),
               food("Spinach", G.FRUIT_VEG, 100)])
    assert [(s.name, s.fresh) for s in p.slices] == [
        ("Spinach", False), ("Rice", False), ("Spinach", True)]


def test_the_plate_fills_up_to_a_kilo_and_a_half():
    assert plate([food("Rice", G.STARCH, 375)]).fill == D("0.5")
    assert plate([food("Rice", G.STARCH, 2400)]).fill == 1


def test_nothing_eaten_is_an_empty_plate():
    for foods in ([], [food("Orange juice", G.JUICE, 200)], [food("Rice", G.STARCH, 0)]):
        assert (plate(foods).fill, plate(foods).slices) == (0, ())


def test_short_names():
    assert short_name("Yogurt or fermented milk, plain") == "Yogurt"
    assert short_name("Tomato (average), raw") == "Tomato"
    assert short_name("Haricots verts, cuits") == "Haricots verts"
    assert short_name("Clementine or Mandarin orange, flesh") == "Clementine"
