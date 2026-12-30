"""Weekly fact sheet builder and Week API against a real Postgres (coach Task 4, spec §2.6-2.7)."""

from __future__ import annotations

import json
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.api import routes_body, routes_meals, routes_products, routes_week
from app.api.auth import CurrentUser, get_current_user
from app.coach.factsheet import build_fact_sheet, llm_view
from app.config import Settings
from app.db import catalogue
from app.db.engine import make_engine
from app.domain.identity import ProductState, Status
from app.domain.quantity import Unit
from app.domain.values import Nutrient, NutrientValue, Source
from app.main import create_app
from app.services import food_info, food_rules

pytestmark = pytest.mark.integration

BACKEND = Path(__file__).resolve().parents[2]
OID = "factsheet-owner-oid-7f3a"
WEEK = "2026-W42"  # Mon 12 Oct .. Sun 18 Oct 2026


@pytest.fixture(scope="module")
def engine():
    base_url = os.environ.get("TEST_DATABASE_URL")
    if not base_url:
        pytest.skip("TEST_DATABASE_URL not set")
    name = f"test_factsheet_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(base_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = make_url(base_url).set(database=name).render_as_string(hide_password=False)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    eng = make_engine(url)
    try:
        yield eng
    finally:
        eng.dispose()
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def client(engine):
    app = create_app(Settings())
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(oid=OID)
    for mod in (routes_meals, routes_body, routes_week):
        app.dependency_overrides[mod.get_db_engine] = lambda: engine

    def connection():
        with engine.begin() as c:
            yield c

    app.dependency_overrides[routes_products.get_connection] = connection
    try:
        yield TestClient(app)
    finally:
        with engine.begin() as c:
            c.execute(
                sa.text(
                    "TRUNCATE meal_item, meal, day, idempotency_key, product_state, "
                    "nutrient_override, nutrient_value, profile_revision, source_record, "
                    "product, active_release, catalogue_release, profile, weight_entry, "
                    "user_account RESTART IDENTITY CASCADE"
                )
            )
            c.execute(sa.text("UPDATE guideline_card SET verified_by_user_at = NULL"))


def _p(v: str) -> NutrientValue:
    return NutrientValue.point(Decimal(v), Source.LABEL)


def _catalogue(engine, products: list[tuple[str, str | None, Unit, dict]]) -> list[int]:
    """Create products and publish them all in one active release."""
    ids = []
    with engine.begin() as c:
        release = catalogue.create_release(c, f"release {uuid.uuid4().hex[:6]}")
        for name, brand, basis, values in products:
            pid = catalogue.insert_product(
                c, owner="catalogue", kind="product", name=name, brand=brand,
                basis_unit=basis, state="as_sold",
            )
            rev = catalogue.add_source_revision(c, pid, Source.LABEL, name, {}, values)
            catalogue.set_product_state(
                c, release, pid, ProductState(Status.ACTIVE), rev.live_revision_id
            )
            ids.append(pid)
            if basis is Unit.ML:  # the importer stores a drink's group from its category
                food_info.save(c, [{"product_id": pid, "food_group": "sugary_drink"}])
        catalogue.activate_release(c, release)
    return ids


def _setup_body(client) -> None:
    r = client.put("/profile", json={
        "sex": "female", "birth_year": 1995, "height_cm": "165", "activity": "1.375",
        "goal": "lose", "pace_pct_per_week": "0.5",
    })
    assert r.status_code == 200, r.text
    for day, kg in (("2026-10-12", "72.6"), ("2026-10-18", "72.1")):
        r = client.put(f"/weights/{day}", json={"kg": kg})
        assert r.status_code == 200, r.text


def _meal(client, day: str) -> int:
    r = client.post("/meals", json={"day": day, "meal_type": "lunch"})
    assert r.status_code == 201, r.text
    return r.json()["meal_id"]


def _add(client, meal_id: int, pid: int, amount: str, unit: str) -> dict:
    r = client.post(
        f"/meals/{meal_id}/items",
        json={"product_id": pid, "amount": amount, "unit": unit, "quantity_source": "weighed"},
        headers={"Idempotency-Key": uuid.uuid4().hex},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _complete(client, day: str) -> None:
    r = client.put(f"/days/{day}/status", json={"status": "complete"})
    assert r.status_code == 200, r.text


@pytest.fixture
def seeded(client, engine):
    """Red Bull Peach Edition (11 g sugars/100 ml) on three complete days, plus its
    Sugarfree variant, an unrelated product and a product with unknown sugars."""
    peach, sugarfree, cola_g, crepe = _catalogue(engine, [
        ("Red Bull Peach Edition", "Red Bull", Unit.ML,
         {Nutrient.SUGARS: _p("11"), Nutrient.ENERGY_KCAL: _p("46")}),
        ("Red Bull Peach Edition Sugarfree", "red bull", Unit.ML,
         {Nutrient.SUGARS: _p("0"), Nutrient.ENERGY_KCAL: _p("3")}),
        # Same name, but a gram basis: never a swap.
        ("Red Bull Peach Edition Zero", "Red Bull", Unit.G,
         {Nutrient.SUGARS: _p("0"), Nutrient.ENERGY_KCAL: _p("3")}),
        ("Homemade crêpes", None, Unit.G,
         {Nutrient.SUGARS: NutrientValue.unknown(Source.LABEL), Nutrient.ENERGY_KCAL: _p("200")}),
    ])
    _setup_body(client)
    items = {}
    for day in ("2026-10-12", "2026-10-13", "2026-10-14"):
        m = _meal(client, day)
        items[day] = (m, _add(client, m, peach, "1000", "ml")["item_id"])
        _add(client, m, crepe, "100", "g")
        _complete(client, day)
    return {"peach": peach, "sugarfree": sugarfree, "zero_g": cola_g, "items": items}


def _sheet(engine) -> dict:
    with engine.connect() as c:
        return build_fact_sheet(c, WEEK)


def _sugar_fact(sheet: dict) -> dict:
    return next(f for f in sheet["facts"] if f["rule"] == "sugars_daily")


def test_fact_sheet_has_no_identity(seeded, engine):
    sheet = _sheet(engine)
    text = json.dumps(sheet)
    assert OID not in text
    for key in ("sex", "birth_year", "height_cm", "activity", "oid", "user"):
        assert f'"{key}"' not in text
    assert sheet["schema_version"] == 1
    assert sheet["week"] == WEEK
    assert sheet["goal"] == {"type": "lose", "pace_pct_per_week": "0.5"}
    assert set(sheet["trend"]) == {"kg_start", "kg_end"}
    assert sheet["days_included"] == ["2026-10-12", "2026-10-13", "2026-10-14"]
    assert sheet["days_missing"] == ["2026-10-15", "2026-10-16", "2026-10-17", "2026-10-18"]
    assert sheet["coverage"].startswith("3 complete days")
    # Decimals are strings, never floats.
    assert not any(isinstance(v, float) for v in _walk(sheet))


def _walk(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)
    else:
        yield obj


def test_hash_stable_and_changes_with_log(seeded, client, engine):
    a, b = _sheet(engine), _sheet(engine)
    assert a["hash"] == b["hash"] and len(a["hash"]) == 64
    m = _meal(client, "2026-10-15")
    _add(client, m, seeded["peach"], "250", "ml")
    assert _sheet(engine)["hash"] != a["hash"]


def test_contributor_and_swap_ids_resolve(seeded, engine):
    sheet = _sheet(engine)
    contributors = [c for f in sheet["facts"] for c in f.get("contributors", [])]
    swaps = [s for f in sheet["facts"] for s in f.get("swaps", [])]
    assert contributors and swaps
    c_ids = [c["id"] for c in contributors]
    s_ids = [s["id"] for s in swaps]
    assert c_ids == [f"C{i + 1}" for i in range(len(c_ids))]
    assert s_ids == [f"S{i + 1}" for i in range(len(s_ids))]
    for f in sheet["facts"]:
        own = {c["id"] for c in f.get("contributors", [])}
        assert all(s["for"] in own for s in f.get("swaps", []))


def test_swap_found_from_catalogue_variant(seeded, engine):
    fact = _sugar_fact(_sheet(engine))
    assert fact["claim"] == "exceeds"
    (top,) = [c for c in fact["contributors"] if c["name"] == "Red Bull Peach Edition"]
    assert top["share"] == ["1.00", "1.00"]
    assert fact["unknown_for"] == ["Homemade crêpes"]
    swaps = [s for s in fact["swaps"] if s["for"] == top["id"]]
    assert [s["name"] for s in swaps] == ["Red Bull Peach Edition Sugarfree"]
    assert swaps[0]["values"] == {
        "from_lower": "11", "to_upper": "0", "unit": "g/100ml", "basis": "catalogue_per_100",
    }


def test_week_endpoint_item_refs_not_in_llm_view(seeded, client):
    r = client.get(f"/week/{WEEK}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["complete_days"] == 3
    assert {c["id"] for c in body["cards"]} >= {"anses_sugars", "who_salt"}
    fact = _sugar_fact(body["fact_sheet"])
    top = fact["contributors"][0]
    expected = [
        {"day": day, "meal_id": m, "item_id": i} for day, (m, i) in seeded["items"].items()
    ]
    assert top["item_refs"] == expected
    view = llm_view(body["fact_sheet"])
    assert "item_refs" not in json.dumps(view)
    assert "item_refs" in json.dumps(body["fact_sheet"])  # llm_view does not mutate
    assert view["hash"] == body["fact_sheet"]["hash"]


def test_week_endpoint_has_the_french_food_guide(client, engine):
    lentils, ham, milk = _catalogue(engine, [
        ("Lentil, cooked", None, Unit.G, {Nutrient.SUGARS: _p("1")}),
        ("Cured ham", None, Unit.G, {Nutrient.SUGARS: _p("0")}),
        ("Milk, whole", None, Unit.G, {Nutrient.SUGARS: _p("5")}),
    ])
    with engine.begin() as c:
        food_info.save(c, [
            {"product_id": lentils, "food_group": "pulses"},
            {"product_id": ham, "food_group": "processed_meat"},
        ])
        food_info.save(c, [{
            "product_id": milk, "food_group": "dairy",
            "milk_sugar_lower": Decimal(5), "milk_sugar_upper": Decimal(5),
        }])
    _setup_body(client)
    for day in ("2026-10-12", "2026-10-14"):
        m = _meal(client, day)
        _add(client, m, lentils, "150", "g")
        _add(client, m, ham, "100", "g")
        _add(client, m, milk, "3000", "g")
        _complete(client, day)
    body = client.get(f"/week/{WEEK}").json()
    assert body["guide"]["source_url"].startswith("https://www.mangerbouger.fr/")
    lines = {x["key"]: x for x in body["guide"]["lines"]}
    assert (lines["pulses"]["status"], lines["pulses"]["lower"]) == ("met", "2")
    assert lines["pulses"]["foods"] == ["Lentil, cooked"]
    assert (lines["processed_meat"]["status"], lines["processed_meat"]["lower"]) == ("over", "200")
    assert lines["fish"]["status"] == "open"  # five days are not logged
    # 150 g of milk sugar a day, and not one gram of it counts.
    sugars = _sugar_fact(body["fact_sheet"])
    assert (sugars["claim"], sugars["values"]["recorded_upper"]) == ("within", "1.5")


def test_target_learns_from_four_logged_weeks(client, engine):
    (food,) = _catalogue(engine, [("Rice, cooked", None, Unit.G, {Nutrient.ENERGY_KCAL: _p("100")})])
    _setup_body(client)
    start = date(2026, 11, 2)  # a Monday; no earlier log
    for i in range(28):
        day = (start + timedelta(days=i)).isoformat()
        _add(client, _meal(client, day), food, "2400", "g")
        _complete(client, day)
        if i % 3 == 0:
            assert client.put(f"/weights/{day}", json={"kg": "72.1"}).status_code == 200
    before = client.get("/targets", params={"day": "2026-11-15"}).json()
    after = client.get("/targets", params={"day": "2026-12-01"}).json()
    sunday = client.get("/targets", params={"day": "2026-12-06"}).json()
    assert before["learned"]["used"] is False
    assert before["maintenance_kcal"] == before["learned"]["formula_kcal"] < 2000
    assert before["learned"]["formula_plus_minus_kcal"] == 400 > after["learned"]["plus_minus_kcal"]
    assert after["learned"]["plus_minus_kcal"] % 10 == 0  # a margin, not a measurement
    # A steady weight on 2400 kcal a day says maintenance is close to 2400.
    assert after["learned"]["used"] is True
    assert 2250 < after["maintenance_kcal"] <= 2400
    assert after["learned"]["logged_days"] == 28
    assert sunday["maintenance_kcal"] == after["maintenance_kcal"]  # fixed for the week


def test_cross_brand_swap_waits_for_its_ingredients(client, engine, monkeypatch):
    """With food rules on, a swap is offered only once its ingredients are known and pass."""
    def values(sugars):
        return {Nutrient.SUGARS: _p(sugars), Nutrient.SALT: _p("0.1"),
                Nutrient.SATURATED_FAT: _p("1"), Nutrient.ENERGY_KCAL: _p("350")}

    high, good, pork, silent = _catalogue(engine, [
        ("Dessert chocolat", "Marque A", Unit.G, values("40")),
        ("Dessert chocolat noir", "Marque B", Unit.G, values("10")),
        ("Dessert chocolat mousse", "Marque C", Unit.G, values("12")),
        ("Dessert chocolat lait", "Marque D", Unit.G, values("14")),
    ])
    codes = {good: "3000000000001", pork: "3000000000002", silent: "3000000000003"}
    with engine.begin() as c:
        food_info.save(c, [
            {"product_id": p, "category": "Desserts", "food_group": "sweet"}
            for p in (high, good, pork, silent)
        ])
        for pid, code in codes.items():
            c.execute(sa.text("UPDATE product SET barcode = :b WHERE id = :i"), {"b": code, "i": pid})
        food_rules.put(c, {"halal": True, "no_pork": True, "no_alcohol": True, "allergens": [],
                           "store": None}, 1)
    _setup_body(client)
    for day in ("2026-10-12", "2026-10-13", "2026-10-14"):
        _add(client, _meal(client, day), high, "500", "g")
        _complete(client, day)

    def swaps():
        body = client.get(f"/week/{WEEK}").json()
        return [s["name"] for s in _sugar_fact(body["fact_sheet"])["swaps"]], body["swaps_to_check"]

    assert swaps() == ([], 3)

    async def record(_client, barcode):
        return {
            codes[good]: {"ingredients_text_fr": "cacao, sucre, lait", "allergens_tags": ["en:milk"]},
            codes[pork]: {"ingredients_text_fr": "cacao, sucre, gélatine de porc"},
            codes[silent]: None,  # Open Food Facts does not know it
        }[barcode]

    monkeypatch.setattr("app.services.swaps.fetch_off_product", record)
    assert client.post(f"/week/{WEEK}/check-swaps").json() == {"checked": 3}
    assert swaps() == (["Dessert chocolat noir (Marque B)"], 0)  # and never asked again
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM food_rules"))


def _user_dish(engine, name: str, values) -> int:
    with engine.begin() as c:
        pid = catalogue.insert_product(
            c, owner="user", kind="dish", name=name, brand=None, basis_unit=Unit.G,
            state="as_prepared", data_generation=1, includes_cooking_additions="unanswered",
        )
        rev = catalogue.add_source_revision(c, pid, Source.MANUAL, "m", {}, values)
        catalogue.set_product_state(c, None, pid, ProductState(Status.ACTIVE), rev.live_revision_id)
    return pid


def test_undeclared_additions_dish_is_open_ended(client, engine):
    (crisps,) = _catalogue(engine, [
        ("Chips nature", None, Unit.G, {Nutrient.SALT: _p("2")}),
    ])
    curry = _user_dish(engine, "Chicken curry", {Nutrient.SALT: _p("1")})
    _setup_body(client)
    m = _meal(client, "2026-10-12")
    _add(client, m, curry, "400", "g")  # 4 g salt recorded, additions undeclared
    _add(client, m, crisps, "100", "g")  # 2 g salt
    _complete(client, "2026-10-12")

    fact = next(f for f in _sheet(engine)["facts"] if f["rule"] == "salt_daily")
    assert fact["claim"] == "exceeds"  # at least 6 g > 5 g
    assert fact["additions_undeclared"] == ["Chicken curry"]
    assert fact["unknown_for"] == []
    curry_c, chips_c = fact["contributors"]
    # Ranked by its recorded lower bound, but open-ended.
    assert curry_c["name"] == "Chicken curry" and curry_c["additions_undeclared"] is True
    assert curry_c["share"][1] is None
    assert chips_c["additions_undeclared"] is False
    # The fact's total has no upper bound, so no share has a positive lower bound.
    assert [c["share"][0] for c in fact["contributors"]] == ["0.00", "0.00"]


@pytest.mark.parametrize("week", ["2026-42", "2026-W54", "2026-W00", "abc", "2026-W4"])
def test_iso_week_validation_422(client, week):
    assert client.get(f"/week/{week}").status_code == 422


def test_swap_product_id_in_week_api_but_not_in_llm_view(seeded, client):
    from app.coach.factsheet import sheet_hash

    body = client.get(f"/week/{WEEK}").json()
    sheet = body["fact_sheet"]
    (swap,) = _sugar_fact(sheet)["swaps"]
    assert swap["product_id"] == seeded["sugarfree"]
    view = llm_view(sheet)
    assert all("product_id" not in s for f in view["facts"] for s in f["swaps"])
    assert "product_id" in json.dumps(sheet)  # llm_view does not mutate
    # Ids the LLM never sees do not change the sheet's hash.
    assert sheet_hash(view) == sheet_hash(sheet) == sheet["hash"]


# --- The plate look: day picture, week board, trends, ideas (docs/design/plate-look.md) ---

_ALL_KNOWN = {n: _p("0") for n in Nutrient}


def _table(engine):
    """Lentils, an apple and milk, with every nutrient known."""
    ids = _catalogue(engine, [
        ("Lentil, cooked", None, Unit.G,
         {**_ALL_KNOWN, Nutrient.ENERGY_KCAL: _p("120"), Nutrient.FIBRE: _p("8"),
          Nutrient.PROTEIN: _p("9"), Nutrient.SALT: _p("0.4")}),
        ("Apple, raw", None, Unit.G,
         {**_ALL_KNOWN, Nutrient.ENERGY_KCAL: _p("52"), Nutrient.FIBRE: _p("2"),
          Nutrient.SUGARS: _p("10")}),
        ("Milk, whole", None, Unit.G,
         {**_ALL_KNOWN, Nutrient.ENERGY_KCAL: _p("65"), Nutrient.SUGARS: _p("5")}),
    ])
    with engine.begin() as c:
        food_info.save(c, [
            {"product_id": ids[0], "food_group": "pulses"},
            {"product_id": ids[1], "food_group": "fruit_veg"},
        ])
        food_info.save(c, [{
            "product_id": ids[2], "food_group": "dairy",
            "milk_sugar_lower": Decimal(5), "milk_sugar_upper": Decimal(5),
        }])
    return ids


def test_day_has_a_plate_and_its_goals(client, engine):
    lentils, apple, milk = _table(engine)
    empty = client.get("/days/2026-10-12").json()
    assert empty["plate"] == {"fill": "0", "slices": []}
    m = _meal(client, "2026-10-12")
    _add(client, m, lentils, "300", "g")
    _add(client, m, apple, "100", "g")
    _add(client, m, milk, "250", "g")
    body = client.get("/days/2026-10-12").json()
    assert [(s["name"], s["family"], s["group"], s["share"]) for s in body["plate"]["slices"]] == [
        ("Apple", "veg", "fruit_veg", "0.25"), ("Lentil", "seed", "pulses", "0.75")]
    assert body["plate"]["slices"][1]["lower"] == body["plate"]["slices"][1]["upper"] == "300"
    assert [(i["group"], i["family"]) for i in body["meals"][0]["items"]] == [
        ("pulses", "seed"), ("fruit_veg", "veg"), ("dairy", "rest")]
    goals = {x["key"]: x for x in body["goals"]["lines"]}
    assert (goals["fibre"]["lower"], goals["fibre"]["left"], goals["fibre"]["sure"]) == ("26", "4", True)
    assert (goals["fruit_veg"]["lower"], goals["fruit_veg"]["target"]) == ("100", "400")
    assert goals["sugars"]["lower"] == "10"  # not the milk's own sugar
    assert goals["protein"]["target"] is None and body["goals"]["energy"]["target"] is None
    _setup_body(client)
    goals = client.get("/days/2026-10-12").json()["goals"]
    assert goals["energy"]["target"] is not None and goals["energy"]["eaten"] == "570"
    assert next(x for x in goals["lines"] if x["key"] == "protein")["target"] is not None


def test_week_board_says_what_each_day_brought(client, engine):
    lentils, apple, _ = _table(engine)
    m = _meal(client, "2026-10-14")
    _add(client, m, lentils, "150", "g")
    _add(client, m, apple, "120", "g")
    lines = {x["key"]: x for x in client.get(f"/week/{WEEK}").json()["guide"]["lines"]}
    assert lines["fruit_veg"]["days"][2] == {
        "day": "2026-10-14", "amount": "120", "foods": ["Apple"]}
    assert [d["amount"] for d in lines["pulses"]["days"]] == ["0", "0", "1", "0", "0", "0", "0"]


def test_trends_leave_a_gap_for_a_week_without_a_complete_day(client, engine):
    lentils, *_ = _table(engine)
    for day, done in (("2026-10-05", False), ("2026-10-12", True), ("2026-10-13", True)):
        _add(client, _meal(client, day), lentils, "300", "g")
        if done:
            _complete(client, day)
    body = client.get("/trends", params={"day": "2026-10-14", "weeks": 3}).json()
    assert [w["iso_week"] for w in body["weeks"]] == ["2026-W40", "2026-W41", "2026-W42"]
    assert [w["complete_days"] for w in body["weeks"]] == [0, 0, 2]
    assert [w["logged"] for w in body["weeks"]] == [False, True, True]
    assert (body["since"], body["changes"]) == (None, {})
    assert body["weeks"][1]["averages"] is None
    assert body["weeks"][2]["averages"]["fibre"] == {"lower": "24", "upper": "24", "sure": True}
    assert body["weeks"][2]["averages"]["salt"] == {"lower": "1.2", "upper": "1.2", "sure": True}
    pulses = next(x for x in body["weeks"][1]["guide"] if x["key"] == "pulses")
    assert (pulses["lower"], pulses["target"]) == ("1", "2")
    assert body["targets"] == {"fibre": "30", "sugars": "100", "saturated_fat": None, "salt": "5"}
    assert client.get("/trends", params={"day": "2026-10-14", "weeks": 60}).status_code == 422


def test_trends_name_a_change_only_when_enough_days_prove_it(client, engine):
    lentils, *_ = _table(engine)
    for week, grams in (("2026-10-05", 200), ("2026-10-12", 400)):
        for n in range(6):
            day = (date.fromisoformat(week) + timedelta(days=n)).isoformat()
            _add(client, _meal(client, day), lentils, str(grams + n), "g")
            _complete(client, day)
    body = client.get("/trends", params={"day": "2026-10-18", "weeks": 12}).json()
    assert body["since"] == "2026-10-05"
    assert body["changes"] == {
        "fibre": "up", "sugars": "unclear", "saturated_fat": "unclear", "salt": "up"}


def test_an_idea_shows_the_day_as_it_would_be_once_added(client, engine):
    lentils, apple, _ = _table(engine)
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM meal_template"))
        tid = c.execute(sa.text(
            "INSERT INTO meal_template (name, name_en, estimate, source_url) "
            "VALUES ('Lentilles', 'Lentils and apple', true, 'http://x') RETURNING id")).scalar_one()
        for pos, (pid, grams) in enumerate(((lentils, 200), (apple, 80))):
            c.execute(sa.text(
                "INSERT INTO meal_template_item (template_id, product_id, grams, position) "
                "VALUES (:t, :p, :g, :n)"), {"t": tid, "p": pid, "g": grams, "n": pos})
    day = "2026-10-12"
    _setup_body(client)
    m = _meal(client, day)
    _add(client, m, apple, "150", "g")
    (idea,) = client.get("/suggestions", params={"day": day, "meal": "dinner"}).json()["suggestions"]
    assert [(s["name"], s["fresh"]) for s in idea["plate"]["slices"]] == [
        ("Apple", False), ("Apple", True), ("Lentil", True)]
    assert idea["notes"] == []
    scale = Decimal(idea["scale"])
    _add(client, m, lentils, str(200 * scale), "g")
    _add(client, m, apple, str(80 * scale), "g")
    after = client.get(f"/days/{day}").json()
    assert after["goals"] == idea["goals"]
    assert after["plate"]["fill"] == idea["plate"]["fill"]


def test_trends_carry_both_ends_of_an_estimate(client, engine):
    lentils, *_ = _table(engine)  # 8 g of fibre per 100 g
    r = client.post(f"/meals/{_meal(client, '2026-10-12')}/items", headers={"Idempotency-Key": "range"}, json={
        "product_id": lentils, "amount": "100", "lower": "50", "upper": "150", "unit": "g",
        "quantity_source": "user_estimate"})
    assert r.status_code == 201, r.text
    _complete(client, "2026-10-12")
    week = client.get("/trends", params={"day": "2026-10-14", "weeks": 1}).json()["weeks"][0]
    assert week["averages"]["fibre"] == {"lower": "4", "upper": "12", "sure": False}


def test_a_change_must_hold_at_both_ends_of_the_estimates(client, engine):
    lentils, *_ = _table(engine)
    for week, (low, high) in (("2026-10-05", (190, 210)), ("2026-10-12", (190, 600))):
        for n in range(6):
            day = (date.fromisoformat(week) + timedelta(days=n)).isoformat()
            client.post(f"/meals/{_meal(client, day)}/items", headers={"Idempotency-Key": day}, json={
                "product_id": lentils, "amount": "200", "lower": str(low + n), "upper": str(high + n), "unit": "g",
                "quantity_source": "user_estimate"})
            _complete(client, day)
    assert client.get("/trends", params={"day": "2026-10-18", "weeks": 12}).json()["changes"]["fibre"] == "unclear"
