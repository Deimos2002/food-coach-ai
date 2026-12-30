"""The meal list, the totals and the saved data agree, whatever fails or runs at the same time."""

from __future__ import annotations

import os
import threading
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url
from test_logging_api import (  # noqa: F401  (fixtures)
    _add,
    _catalogue_product,
    _count_items,
    _meal,
    _p,
    client,
    engine,
)

from app.db.engine import make_engine
from app.domain.quantity import Unit
from app.domain.values import Nutrient as N
from app.services import logging as svc

pytestmark = pytest.mark.integration
DAY = "2026-10-12"


@pytest.fixture
def food(engine):  # noqa: F811
    return _catalogue_product(engine, f"Food {uuid.uuid4().hex[:6]}", Unit.G, {N.ENERGY_KCAL: _p("200")})


def _dish(client, meal_id, foods, key="dish-1"):  # noqa: F811
    return client.post(f"/meals/{meal_id}/foods", headers={"Idempotency-Key": key}, json={"foods": [
        {"product_id": p, "amount": a, "unit": "g", "quantity_source": "user_estimate", "dish": "Salmon and lentils"}
        for p, a in foods
    ]})


def _day(client, day=DAY):  # noqa: F811
    return client.get(f"/days/{day}").json()


# --- a dish is one write -----------------------------------------------------------------------


@pytest.mark.parametrize("broken", [0, 1, 2])
def test_a_dish_that_fails_at_any_food_saves_nothing_and_can_be_retried(client, engine, food, broken):  # noqa: F811
    foods = [(food, "195"), (food, "150"), (food, "80")]
    wrong = [(-1 if n == broken else p, a) for n, (p, a) in enumerate(foods)]
    meal_id = _meal(client, meal_type="dinner")
    assert _dish(client, meal_id, wrong).status_code == 404
    assert _count_items(engine) == 0 and _day(client)["status"] == "not_logged"
    assert len(_dish(client, meal_id, foods).json()["items"]) == 3
    assert _count_items(engine) == 3


def test_a_dish_sent_again_after_a_lost_answer_is_not_added_twice(client, engine, food):  # noqa: F811
    meal_id = _meal(client, meal_type="dinner")
    first = _dish(client, meal_id, [(food, "195"), (food, "150")]).json()
    assert _dish(client, meal_id, [(food, "195"), (food, "150")]).json() == first
    assert _count_items(engine) == 2
    # The same key for other foods is a mistake, and changes nothing.
    assert _dish(client, meal_id, [(food, "195"), (food, "151")]).status_code == 409
    assert _count_items(engine) == 2


# --- one meal of each type ---------------------------------------------------------------------


def test_two_screens_adding_a_breakfast_get_the_same_one(client, engine, food):  # noqa: F811
    ids, gate = [], threading.Barrier(8)

    def open_breakfast():
        gate.wait()
        ids.append(_meal(client, meal_type="breakfast"))

    threads = [threading.Thread(target=open_breakfast) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(ids) == 8 and len(set(ids)) == 1
    _add(client, ids[0], food)
    view = _day(client)
    listed = sum(Decimal(i["nutrients"]["energy_kcal"]["lower"]) for m in view["meals"] for i in m["items"])
    assert len(view["meals"]) == 1 and listed == Decimal(view["nutrients"]["energy_kcal"]["recorded"]["lower"]) == 200


# --- a day without food ------------------------------------------------------------------------


def test_a_day_without_food_cannot_be_complete(client, food):  # noqa: F811
    done = lambda: client.put(f"/days/{DAY}/status", json={"status": "complete"})
    assert done().status_code == 422
    client.put(f"/meals/{_meal(client)}/skipped", json={"skipped": True})
    assert done().status_code == 422 and _day(client)["status"] == "not_logged"
    item = _add(client, _meal(client), food).json()["item_id"]
    assert done().json()["status"] == "complete"
    client.delete(f"/meal-items/{item}")
    assert _day(client)["status"] == "partial" and done().status_code == 422


# --- skipped or eaten --------------------------------------------------------------------------


def test_a_meal_is_skipped_or_eaten_never_both(client, food):  # noqa: F811
    meal_id = _meal(client)
    skip = lambda m, on: client.put(f"/meals/{m}/skipped", json={"skipped": on})
    assert skip(meal_id, True).status_code == 200
    item = _add(client, meal_id, food).json()["item_id"]  # eating after all
    assert _day(client)["meals"][0]["skipped"] is False
    refused = skip(meal_id, True)
    assert refused.status_code == 409 and "Remove the food first" in refused.json()["detail"]
    assert skip(meal_id, False).status_code == 200
    dinner = _meal(client, meal_type="dinner")
    skip(dinner, True)
    assert client.post(f"/meal-items/{item}/move", json={"meal_id": dinner}).status_code == 200
    assert [m["skipped"] for m in _day(client)["meals"]] == [False, False]
    assert skip(999999, True).status_code == 404


def test_skipping_waits_for_a_food_being_added(client, engine, food):  # noqa: F811
    meal_id = _meal(client)
    answer = []
    with engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO user_account (entra_oid) VALUES ('test-owner') ON CONFLICT DO NOTHING"))
    with engine.begin() as conn:
        payload = svc.AddItemIn(product_id=food, amount=100, unit="g", quantity_source="weighed")
        svc.add_item(conn, meal_id, "slow", payload, 1, datetime.now(UTC))
        thread = threading.Thread(target=lambda: answer.append(
            client.put(f"/meals/{meal_id}/skipped", json={"skipped": True}).status_code))
        thread.start()
        thread.join(0.5)
        assert not answer
    thread.join()
    assert answer == [409] and _day(client)["meals"][0]["skipped"] is False


# --- logs from before these rules ---------------------------------------------------------------


def test_the_migration_puts_duplicates_together_and_loses_no_food():
    base_url = os.environ["TEST_DATABASE_URL"]
    name = f"test_one_meal_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(base_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = make_url(base_url).set(database=name).render_as_string(hide_password=False)
    backend = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    eng = make_engine(url)
    try:
        command.upgrade(cfg, "0009_france_first")
        product = _catalogue_product(eng, "Food", Unit.G, {N.ENERGY_KCAL: _p("200")})
        with eng.begin() as c:
            revision = c.execute(sa.text("SELECT id FROM profile_revision")).scalar_one()
            for day, kind, skipped, foods in (
                ("2026-12-26", "breakfast", False, 1), ("2026-12-26", "breakfast", True, 2),
                ("2026-12-26", "lunch", True, 1), ("2026-12-27", "breakfast", True, 0),
            ):
                meal_id = c.execute(sa.text(
                    "INSERT INTO meal (day, meal_type, skipped, data_generation) VALUES (:d, :t, :s, 1) RETURNING id"
                ), {"d": day, "t": kind, "s": skipped}).scalar_one()
                for _ in range(foods):
                    c.execute(sa.text(
                        "INSERT INTO meal_item (meal_id, requested_product_id, resolved_product_id, profile_revision_id,"
                        " qty_kind, qty_value, qty_lower, qty_upper, unit, qty_source, nutrients, logged_at,"
                        " data_generation) VALUES (:m, :p, :p, :r, 'recorded', 100, 100, 100, 'g', 'weighed', '{}', now(), 1)"
                    ), {"m": meal_id, "p": product, "r": revision})
            for day in ("2026-12-26", "2026-12-27"):
                c.execute(sa.text("INSERT INTO day VALUES (:d, 'complete', now(), 1)"), {"d": day})
        command.upgrade(cfg, "head")
        with eng.connect() as c:
            assert c.execute(sa.text(
                "SELECT m.day::text, meal_type, skipped, count(i.id) FROM meal m LEFT JOIN meal_item i ON i.meal_id = m.id"
                " GROUP BY m.id ORDER BY m.id")).all() == [
                ("2026-12-26", "breakfast", False, 3), ("2026-12-26", "lunch", False, 1), ("2026-12-27", "breakfast", True, 0)]
            assert c.execute(sa.text("SELECT status, completed_at IS NULL FROM day ORDER BY day")).all() == [
                ("complete", False), ("not_logged", True)]
        command.downgrade(cfg, "0009_france_first")
        command.upgrade(cfg, "head")
    finally:
        eng.dispose()
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
