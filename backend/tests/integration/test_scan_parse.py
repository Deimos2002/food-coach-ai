"""Barcode scan and typed sentences against a real Postgres (France-first design)."""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest
import respx
import sqlalchemy as sa
from test_food_rules_api import client, engine  # noqa: F401  (shared fixtures)

from app.api import routes_meals, routes_saved
from app.db import catalogue
from app.db.engine import get_engine
from app.domain.identity import ProductState, Status
from app.domain.quantity import Unit
from app.domain.values import Nutrient, NutrientValue, Source
from app.services import food_info
from app.services.saved import create_alias
from app.services.search import by_barcode, search

pytestmark = pytest.mark.integration
OFF = "https://world.openfoodfacts.org/api/v2/product/{}.json"
NO_RULES = {"halal": False, "no_pork": False, "no_alcohol": False, "allergens": []}


def product(conn, name: str, name_en: str, group: str, everyday=None, barcode=None) -> int:
    pid = catalogue.insert_product(
        conn, owner="catalogue", kind="product", name=name, brand="Brand" if barcode else None,
        basis_unit=Unit.G, state="as_sold", barcode=barcode,
    )
    values = {n: NutrientValue.unknown(Source.CIQUAL) for n in Nutrient}
    values[Nutrient.ENERGY_KCAL] = NutrientValue.point(Decimal(100), Source.CIQUAL)
    done = catalogue.add_source_revision(conn, pid, Source.CIQUAL, name, {}, values)
    catalogue.set_product_state(conn, None, pid, ProductState(Status.ACTIVE), done.live_revision_id)
    conn.execute(sa.text("UPDATE product SET name_en = :e WHERE id = :p"), {"e": name_en, "p": pid})
    food_info.save(conn, [{"product_id": pid, "food_group": group}])
    if everyday:
        names, portion, piece = everyday
        conn.execute(
            sa.text("INSERT INTO everyday_food (product_id, names, portion, piece) "
                    "VALUES (:p, :n, :po, :pi)"),
            {"p": pid, "n": names, "po": portion, "pi": piece},
        )
    return pid


@pytest.fixture(scope="module")
def foods(engine):  # noqa: F811
    with engine.begin() as c:
        ids = {
            "egg": product(c, "Oeuf, dur", "Egg, hard-boiled", "eggs", (["œuf", "egg"], 100, 50)),
            "ham": product(c, "Jambon cuit", "Cooked ham", "processed_meat", (["jambon"], 40, 40)),
            "biscuit": product(c, "Biscuits choco", "Biscuits choco", "sweet", barcode="0300000000113"),
        }
        template = c.execute(sa.text(
            "INSERT INTO meal_template (name, name_en) VALUES ('Oeufs au jambon', 'Ham and eggs') "
            "RETURNING id")).scalar_one()
        for i, (key, grams) in enumerate((("egg", 100), ("ham", 50))):
            c.execute(sa.text(
                "INSERT INTO meal_template_item (template_id, product_id, grams, position) "
                "VALUES (:t, :p, :g, :i)"), {"t": template, "p": ids[key], "g": grams, "i": i})
    return ids


@pytest.fixture
def api(client, engine):  # noqa: F811
    for source in (get_engine, routes_meals.get_db_engine, routes_saved.get_db_engine):
        client.app.dependency_overrides[source] = lambda: engine
    client.put("/food-rules", json=NO_RULES)
    return client


def test_a_sentence_becomes_choices_to_confirm(api, foods):
    body = api.post("/parse", json={"text": "2 œufs, 30 g de jambon et du gloubiboulga"}).json()
    eggs, ham, unknown = body
    assert (eggs["sure"], ham["sure"], unknown["sure"]) == (True, True, False)
    egg = eggs["choices"][0]["items"][0]
    assert (egg["product_id"], egg["amount"], egg["lower"], egg["upper"]) == (
        foods["egg"], "100", "85", "115")
    assert ham["choices"][0]["items"][0]["lower"] is None  # a typed weight is not a range
    assert unknown["choices"] == []
    assert (eggs["text"], eggs["choices"][0]["label"]) == ("2 œufs", "Œuf")
    assert eggs["choices"][0]["rules"] is None  # no rule set


def test_a_dish_becomes_its_ingredients_and_carries_the_rules(api, foods):
    api.put("/food-rules", json={**NO_RULES, "no_pork": True})
    (dish,) = api.post("/parse", json={"text": "oeufs au jambon"}).json()
    choice = dish["choices"][0]
    assert dish["sure"] and choice["dish"] == "Oeufs au jambon"
    assert [i["amount"] for i in choice["items"]] == ["100.0", "50.0"]
    assert choice["rules"]["status"] == "avoid"


def test_the_users_own_word_wins_and_keeps_the_other_names(api, engine, foods):  # noqa: F811
    with engine.begin() as c:
        create_alias(c, "mon œuf du matin", foods["egg"], 1)
        # Saving an alias used to drop the English name from search.
        for q in ("hard-boiled", "matin", "œuf"):
            assert foods["egg"] in [r.get("product_id") for r in search(c, q)], q
    (p,) = api.post("/parse", json={"text": "un œuf du matin"}).json()
    assert p["choices"][0]["items"][0]["product_id"] == foods["egg"]


def test_every_food_shown_in_a_list_says_what_kind_it_is(api, foods):
    """The app draws each food's mark from it, as on the plate."""
    def kind(food):
        return food["group"], food["family"]

    ham, biscuit = foods["ham"], foods["biscuit"]
    hits = api.get("/search", params={"q": "jambon"}).json()
    assert [kind(h) for h in hits if h["type"] == "product"] == [("processed_meat", "limit")]
    (dish,) = [h for h in hits if h["type"] == "meal"]
    assert {s["family"]: s["lower"] for s in dish["plate"]["slices"]} == {"rest": "100", "limit": "50"}
    template = api.get(f"/meal-templates/{dish['template_id']}").json()
    assert [kind(i) for i in template["items"]] == [("eggs", "rest"), ("processed_meat", "limit")]
    (said,) = api.post("/parse", json={"text": "un œuf"}).json()
    assert kind(said["choices"][0]["items"][0]) == ("eggs", "rest")
    assert kind(api.post("/scan/0300000000113").json()) == ("sweet", "limit")

    page = api.get(f"/products/{ham}").json()
    assert (kind(page), page["name_en"]) == (("processed_meat", "limit"), "Cooked ham")

    meal = api.post("/meals", json={"day": "2026-10-13", "meal_type": "snack"}).json()["meal_id"]
    added = api.post(f"/meals/{meal}/items", headers={"Idempotency-Key": "kinds"}, json={
        "product_id": biscuit, "amount": "30", "unit": "g", "quantity_source": "weighed"})
    assert added.status_code == 201, added.text
    (recent,) = api.get("/recent-items").json()
    assert (kind(recent), recent["name_en"]) == (("sweet", "limit"), "Biscuits choco")
    api.post("/saved-meals", json={
        "name": "Goûter", "items": [{"product_id": biscuit, "amount": "30", "unit": "g"}]})
    assert kind(api.get("/saved-meals").json()[0]["items"][0]) == ("sweet", "limit")


def test_foods_can_be_tried_on_a_day_without_logging_them(api, engine, foods):  # noqa: F811
    def food(key, amount):
        return {"product_id": foods[key], "amount": amount, "unit": "g",
                "quantity_source": "user_estimate"}

    def add(key, amount):
        return api.post(f"/meals/{meal}/items", headers={"Idempotency-Key": f"try-{key}"},
                        json=food(key, amount))

    def rows():
        with engine.connect() as c:
            return [c.execute(sa.text(f"SELECT count(*) FROM {t}")).scalar_one()
                    for t in ("day", "meal", "meal_item", "idempotency_key")]

    day = "2026-10-20"
    meal = api.post("/meals", json={"day": day, "meal_type": "lunch"}).json()["meal_id"]
    assert add("egg", "100").status_code == 201
    before, logged = rows(), api.get(f"/days/{day}").json()

    tried = api.post(f"/days/{day}/try", json={"foods": [food("ham", "50")]})
    assert tried.status_code == 200, tried.text
    slices = {s["name"]: s["fresh"] for s in tried.json()["plate"]["slices"]}
    assert slices == {"Oeuf": False, "Jambon cuit": True}
    assert rows() == before and api.get(f"/days/{day}").json() == logged

    assert add("ham", "50").status_code == 201
    real = api.get(f"/days/{day}").json()
    assert tried.json()["goals"] == real["goals"]
    # The same slices; the ones being tried are drawn last.
    drawn = {s["name"]: {**s, "fresh": False} for s in tried.json()["plate"]["slices"]}
    assert drawn == {s["name"]: s for s in real["plate"]["slices"]}


def test_trying_a_food_that_cannot_be_logged_says_why(api, foods):
    unknown = {"product_id": 999999, "amount": "50", "unit": "g", "quantity_source": "user_estimate"}
    assert api.post("/days/2026-10-21/try", json={"foods": [unknown]}).status_code == 404
    assert api.post("/days/2026-10-21/try", json={"foods": []}).status_code == 422


@pytest.mark.parametrize("text", ["", "x" * 501])
def test_sentence_limits(api, text):
    assert api.post("/parse", json={"text": text}).status_code == 422


@respx.mock
def test_scan_finds_the_catalogue_first_without_asking_anyone(api, foods):
    for code in ("0300000000113", "300000000113"):
        r = api.post(f"/scan/{code}")
        assert (r.status_code, r.json()["product_id"]) == (200, foods["biscuit"])
    assert not respx.calls


@respx.mock
def test_scan_reads_ingredients_when_rules_are_set(api, foods):
    api.put("/food-rules", json={**NO_RULES, "no_pork": True})
    route = respx.get(OFF.format("0300000000113")).respond(json={"status": 1, "product": {
        "code": "0300000000113", "ingredients_text_fr": "farine, gélatine de porc"}})
    for _ in range(2):
        assert api.post("/scan/0300000000113").status_code == 200
    assert route.call_count == 1  # read once, then remembered
    rules = api.get(f"/products/{foods['biscuit']}").json()["rules"]
    assert rules["status"] == "avoid"


@respx.mock
def test_scan_imports_a_new_product_once(api, engine):  # noqa: F811
    route = respx.get(OFF.format("3017620422003")).respond(json={"status": 1, "product": {
        "code": "3017620422003", "product_name": "Pâte à tartiner", "quantity": "400 g",
        "nutriments": {"energy-kcal_100g": 539}}})
    first, second = (api.post("/scan/3017620422003").json() for _ in range(2))
    assert first["name"] == "Pâte à tartiner" and first["product_id"] == second["product_id"]
    assert route.call_count == 1
    with engine.connect() as c:
        assert by_barcode(c, "3017620422003")["kcal_per_100"] == 539


@respx.mock
def test_scan_failures_are_told_apart(api):
    respx.get(OFF.format("11111111")).respond(404)
    respx.get(OFF.format("22222222")).mock(side_effect=httpx.ConnectTimeout("slow"))
    respx.get(OFF.format("33333333")).respond(json={"status": 1, "product": {"code": "33333333"}})
    assert api.post("/scan/11111111").status_code == 404
    assert api.post("/scan/22222222").status_code == 503
    needs = api.post("/scan/33333333")
    assert (needs.status_code, needs.json()["needs_basis"]) == (409, True)
    assert api.post("/scan/33333333", params={"basis": "g"}).status_code == 200
    assert api.post("/scan/abc").status_code == 422


def test_suggestions_follow_the_rules_and_say_what_is_unknown(api, foods):
    url = "/suggestions?day=2026-12-29&meal=lunch"
    free = api.get(url).json()
    assert [s["name"] for s in free["suggestions"]] == ["Ham and eggs"]
    assert "Its salt is not fully known." in free["suggestions"][0]["cautions"]
    api.put("/food-rules", json={**NO_RULES, "no_pork": True})
    assert api.get(url).json() == {"meal_kcal": None, "left_out": 1, "suggestions": []}
    assert api.get("/suggestions?day=2026-12-29&meal=brunch").status_code == 422
