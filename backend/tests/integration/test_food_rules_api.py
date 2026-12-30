"""Food rules and food facts against a real Postgres (France-first design)."""

from __future__ import annotations

import os
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.api import routes_products
from app.api.auth import CurrentUser, get_current_user
from app.config import Settings
from app.db.engine import make_engine
from app.domain.food_groups import FoodGroup
from app.domain.food_rules import check
from app.importers.off import import_off_product
from app.main import create_app
from app.services import food_info, food_rules
from app.services.privacy import build_export, delete_all_data, verify_below

pytestmark = pytest.mark.integration
BACKEND = Path(__file__).resolve().parents[2]
OID = "food-rules-owner"


@pytest.fixture(scope="module")
def engine():
    base_url = os.environ.get("TEST_DATABASE_URL")
    if not base_url:
        pytest.skip("TEST_DATABASE_URL not set")
    name = f"test_food_rules_{uuid.uuid4().hex[:12]}"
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

    def connection():
        with engine.begin() as c:
            yield c

    app.dependency_overrides[routes_products.get_connection] = connection
    return TestClient(app)


def test_rules_start_empty_and_are_saved(client, engine):
    body = client.get("/food-rules").json()
    assert (body["halal"], body["allergens"], body["store"]) == (False, [], None)
    assert len(body["options"]) == 14
    new = {"halal": True, "no_pork": True, "no_alcohol": True, "allergens": ["nuts", "milk", "nuts"],
           "store": " Leclerc "}
    r = client.put("/food-rules", json=new)
    assert r.status_code == 200, r.text
    assert (r.json()["allergens"], r.json()["store"]) == (["milk", "nuts"], "Leclerc")
    with engine.connect() as c:
        rules, store = food_rules.load(c)
    assert rules.halal and rules.allergens == {"milk", "nuts"} and store == "Leclerc"


def test_unknown_allergen_is_rejected_not_ignored(client):
    r = client.put("/food-rules", json={
        "halal": False, "no_pork": False, "no_alcohol": False, "allergens": ["kryptonite"],
    })
    assert r.status_code == 422


def test_off_record_gives_the_facts_the_rules_need(client, engine):
    record = {
        "code": "3000000000017", "product_name": "Mousse au chocolat", "quantity": "100 g",
        "ingredients_text_fr": "lait, sucre, gélatine de porc", "allergens_tags": ["en:milk"],
        "traces_tags": ["en:nuts"], "labels_tags": [], "stores": "Leclerc",
        "main_category_en": "Desserts", "nutriments": {"sugars_100g": Decimal(20)},
    }
    bare = {"code": "3000000000024", "product_name": "Mousse", "quantity": "100 g"}
    with engine.begin() as c:
        pid = import_off_product(c, record, None, 1)
        bare_id = import_off_product(c, bare, None, 1)
        infos = food_info.load(c, [pid, bare_id])
    info = infos[pid]
    assert (info.group, info.category, info.stores, info.checked) == (
        FoodGroup.SWEET, "Desserts", "Leclerc", True)
    client.put("/food-rules", json={
        "halal": True, "no_pork": True, "no_alcohol": True, "allergens": []})
    with engine.connect() as c:
        rules, _ = food_rules.load(c)
    assert check(info.food, rules).status == "avoid"
    # No ingredients entered: unknown, never "none".
    assert infos[bare_id].food.allergens is None
    assert check(infos[bare_id].food, rules).status == "unsure"


def test_rules_are_exported_and_purged(client, engine, tmp_path):
    client.put("/food-rules", json={
        "halal": True, "no_pork": False, "no_alcohol": False, "allergens": ["milk"]})
    with engine.connect() as c:
        exported = build_export(c)
    assert exported["food_rules"][0]["allergens"] == ["milk"]
    assert {r["category"] for r in exported["product_info"]} >= {"Desserts"}
    (tmp_path / ".ledger-volume").touch()
    done = delete_all_data(engine, OID, tmp_path / "ledger.jsonl")
    assert done["deleted"]["food_rules"] == 1
    with engine.connect() as c:
        assert not any(verify_below(c, done["generation"]).values())
        assert food_rules.get(c)["halal"] is False


def test_a_food_found_by_search_carries_what_its_page_says(client, engine):
    with engine.begin() as c:
        import_off_product(c, {
            "code": "3000000000031", "product_name": "Lait demi", "quantity": "100 g", "ingredients_text_fr": "lait",
            "nutriments": {"energy-kcal_100g": Decimal(46)}}, None, 1)
    none = {"halal": False, "no_pork": False, "no_alcohol": False}
    client.put("/food-rules", json={**none, "allergens": []})
    (hit,) = client.get("/search", params={"q": "lait demi"}).json()
    assert hit["rules"] is None and hit["barcode"] == "3000000000031"
    client.put("/food-rules", json={**none, "allergens": ["milk"]})
    (hit,) = client.get("/search", params={"q": "lait demi"}).json()
    assert (hit["rules"]["status"], hit["rules"]["reasons"]) == ("avoid", ["contains milk"])
    assert client.get(f"/products/{hit['product_id']}").json()["rules"]["status"] == "avoid"
    client.put("/food-rules", json={**none, "allergens": []})
