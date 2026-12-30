"""Coach service, budget and routes against a real Postgres (coach Task 7, spec §3.1, §5).

Every LLM call goes through ``FakeLlmClient`` (or a local blocking double): no network.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.api import routes_body, routes_coach, routes_meals, routes_week
from app.api.auth import CurrentUser, get_current_user
from app.coach import budget, note, service
from app.coach.factsheet import build_fact_sheet
from app.coach.llm import FakeLlmClient, LlmContentFiltered, LlmError, LlmResult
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
OID = "coach-owner-oid-91c2"
WEEK = "2026-W42"  # Mon 12 Oct .. Sun 18 Oct 2026


def _settings(**kw) -> Settings:
    base = {
        "coach_allow_global": True,
        "azure_openai_deployment": "test-deployment",
        "coach_price_in_per_1k": Decimal("0.001"),
        "coach_price_out_per_1k": Decimal("0.002"),
        "coach_monthly_cap_eur": Decimal(2),
        "coach_log_text": False,
    }
    base.update(kw)
    return Settings(**base)


@pytest.fixture(scope="module")
def engine():
    base_url = os.environ.get("TEST_DATABASE_URL")
    if not base_url:
        pytest.skip("TEST_DATABASE_URL not set")
    name = f"test_coach_{uuid.uuid4().hex[:12]}"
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


def _make_client(engine, settings: Settings, llm) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(oid=OID)
    for mod in (routes_meals, routes_body, routes_week, routes_coach):
        app.dependency_overrides[mod.get_db_engine] = lambda: engine
    app.dependency_overrides[routes_coach.get_llm_client] = lambda: llm
    return TestClient(app)


@pytest.fixture
def setup_client(engine):
    """A client for seeding data (its LLM must never be called)."""
    try:
        yield _make_client(engine, _settings(), FakeLlmClient(responses=[]))
    finally:
        with engine.begin() as c:
            c.execute(
                sa.text(
                    "TRUNCATE coach_feedback, llm_call, coach_review, llm_budget, "
                    "meal_item, meal, day, idempotency_key, product_state, "
                    "nutrient_override, nutrient_value, profile_revision, source_record, "
                    "product, active_release, catalogue_release, profile, weight_entry, "
                    "user_account RESTART IDENTITY CASCADE"
                )
            )


def _p(v: str) -> NutrientValue:
    return NutrientValue.point(Decimal(v), Source.LABEL)


def _catalogue(engine, products, *, more: bool = False) -> list[int]:
    """A new catalogue, or with ``more`` further products in the active one."""
    ids = []
    with engine.begin() as c:
        release = (c.execute(sa.text("SELECT release_id FROM active_release")).scalar_one() if more
                   else catalogue.create_release(c, f"release {uuid.uuid4().hex[:6]}"))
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
        if not more:
            catalogue.activate_release(c, release)
    return ids


def _seed(client, engine, complete_days: int = 3) -> None:
    peach, _sf, _zero, crepe = _catalogue(engine, [
        ("Red Bull Peach Edition", "Red Bull", Unit.ML,
         {Nutrient.SUGARS: _p("11"), Nutrient.ENERGY_KCAL: _p("46")}),
        ("Red Bull Peach Edition Sugarfree", "red bull", Unit.ML,
         {Nutrient.SUGARS: _p("0"), Nutrient.ENERGY_KCAL: _p("3")}),
        ("Red Bull Peach Edition Zero", "Red Bull", Unit.G,
         {Nutrient.SUGARS: _p("0"), Nutrient.ENERGY_KCAL: _p("3")}),
        ("Homemade crêpes", None, Unit.G,
         {Nutrient.SUGARS: NutrientValue.unknown(Source.LABEL), Nutrient.ENERGY_KCAL: _p("200")}),
    ])
    r = client.put("/profile", json={
        "sex": "female", "birth_year": 1995, "height_cm": "165", "activity": "1.375",
        "goal": "lose", "pace_pct_per_week": "0.5",
    })
    assert r.status_code == 200, r.text
    for day, kg in (("2026-10-12", "72.6"), ("2026-10-18", "72.1")):
        r = client.put(f"/weights/{day}", json={"kg": kg})
        assert r.status_code == 200, r.text
    for day in ("2026-10-12", "2026-10-13", "2026-10-14")[:complete_days]:
        r = client.post("/meals", json={"day": day, "meal_type": "lunch"})
        assert r.status_code == 201, r.text
        m = r.json()["meal_id"]
        for pid, amount, unit in ((peach, "1000", "ml"), (crepe, "100", "g")):
            r = client.post(
                f"/meals/{m}/items",
                json={"product_id": pid, "amount": amount, "unit": unit,
                      "quantity_source": "weighed"},
                headers={"Idempotency-Key": uuid.uuid4().hex},
            )
            assert r.status_code == 201, r.text
        r = client.put(f"/days/{day}/status", json={"status": "complete"})
        assert r.status_code == 200, r.text


@pytest.fixture
def seeded(setup_client, engine):
    _seed(setup_client, engine)
    with engine.connect() as c:
        return build_fact_sheet(c, WEEK)


def _valid(_sheet=None) -> str:
    """A note that passes on the seeded week: a litre of an energy drink at 3 lunches."""
    return json.dumps({
        "opening": "There is a sweet drink at 3 lunches this week.",
        "main": {"title": "Water with lunch",
                 "do": "At every lunch, pour water in place of the sweet drink.",
                 "when": "When you sit down to lunch, put the water jug on the table."},
        "second": {"title": "A fruit after dinner",
                   "do": "Finish dinner with an apple or a clementine on 4 days."},
    })


def _invalid(_sheet=None) -> str:
    return _valid().replace("Water with lunch", "Water at 999 lunches")


def _rows(engine, table: str) -> list[dict]:
    with engine.connect() as c:
        return [dict(r) for r in c.execute(sa.text(f"SELECT * FROM {table} ORDER BY id")).mappings()]


def _budget(engine) -> dict | None:
    with engine.connect() as c:
        r = c.execute(sa.text("SELECT * FROM llm_budget")).mappings().first()
        return dict(r) if r else None


# --- tests -------------------------------------------------------------------------------


def test_insufficient_data_no_call(setup_client, engine):
    _seed(setup_client, engine, complete_days=2)
    fake = FakeLlmClient(responses=[])
    r = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "insufficient_data"
    assert fake.calls == []
    assert _rows(engine, "llm_call") == []
    assert _budget(engine) is None


def test_valid_first_try_stored_with_llm_call_row(seeded, engine):
    fake = FakeLlmClient(responses=["```json\n" + _valid(seeded) + "\n```"])
    client = _make_client(engine, _settings(), fake)
    r = client.post(f"/coach/weeks/{WEEK}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok"
    review = body["review"]
    assert review["source"] == "llm" and review["fallback_reason"] is None
    assert review["prompt_version"] == note.PROMPT_VERSION
    advice, idea = review["suggestions"]
    assert idea["title"] == "A fruit after dinner" and "no fruit or vegetables" in idea["why"]
    assert advice["title"] == "Water with lunch" and advice["opening"] and advice["when"]
    assert "3 sweet drinks" in advice["why"] and "3.0 litres" in advice["why"]  # the app's own words
    assert advice["figure"]["rows"] == [{"label": "Lunch", "days": [1, 1, 1, 0, 0, 0, 0]}]
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["temperature"] == 0.3 and call["max_tokens"] == note.MAX_TOKENS
    assert call["json_schema"]["name"] and "schema" in call["json_schema"]
    (row,) = _rows(engine, "llm_call")
    assert row["review_id"] == review["id"] and row["attempt"] == 1
    assert row["validation_ok"] is True and row["deployment"] == "test-deployment"
    assert row["data_generation"] == 1
    b = _budget(engine)
    assert b["reserved_eur"] == 0 and b["spent_eur"] == 0  # fake reports 0 tokens
    # Same sheet: the stored review is returned, no new call.
    again = client.post(f"/coach/weeks/{WEEK}")
    assert again.json()["review"]["id"] == review["id"]
    assert len(fake.calls) == 1
    got = client.get(f"/coach/weeks/{WEEK}")
    assert got.status_code == 200 and got.json()["review"]["id"] == review["id"]


def test_get_missing_review_404(setup_client, engine):
    r = _make_client(engine, _settings(), FakeLlmClient(responses=[])).get(
        f"/coach/weeks/{WEEK}"
    )
    assert r.status_code == 404


def test_invalid_then_valid_retry(seeded, engine):
    fake = FakeLlmClient(responses=[_invalid(seeded), _valid(seeded)])
    r = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    review = r.json()["review"]
    assert review["source"] == "llm"
    assert len(fake.calls) == 2
    retry_msgs = fake.calls[1]["messages"]
    assert retry_msgs[1]["role"] == "assistant"
    assert "999" in retry_msgs[2]["content"]  # validator errors fed back
    rows = _rows(engine, "llm_call")
    assert [r["attempt"] for r in rows] == [1, 2]
    assert rows[0]["validation_ok"] is False and rows[0]["validation_errors"]
    assert rows[1]["validation_ok"] is True


def test_invalid_twice_falls_back_to_template(seeded, engine):
    fake = FakeLlmClient(responses=[_invalid(seeded), _invalid(seeded)])
    r = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    review = r.json()["review"]
    assert review["source"] == "template" and review["fallback_reason"] == "validation"
    assert review["suggestions"] == [] and r.json()["status"] == "unavailable"
    assert "accuracy checks" in r.json()["message"]
    assert len(fake.calls) == 2
    assert [row["validation_ok"] for row in _rows(engine, "llm_call")] == [False, False]


def test_budget_exceeded_falls_back_no_call(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    r = _make_client(engine, _settings(coach_monthly_cap_eur=Decimal(0)), fake).post(
        f"/coach/weeks/{WEEK}"
    )
    review = r.json()["review"]
    assert review["source"] == "template" and review["fallback_reason"] == "budget"
    assert fake.calls == []
    assert _rows(engine, "llm_call") == []


def test_llm_error_releases_budget_and_falls_back(seeded, engine):
    fake = FakeLlmClient(responses=[LlmError("429 Too Many Requests")])
    r = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    assert r.status_code == 200, r.text
    review = r.json()["review"]
    assert review["source"] == "template" and review["fallback_reason"] == "llm_error"
    assert review["suggestions"] == [] and r.json()["status"] == "unavailable"
    b = _budget(engine)
    assert b["reserved_eur"] == 0 and b["spent_eur"] == 0
    (row,) = _rows(engine, "llm_call")
    assert row["validation_ok"] is None and row["input_tokens"] is None


def test_content_filtered_releases_budget_and_falls_back(seeded, engine):
    """A content_filter 400 (Azure Prompt Shields) is still an LlmError to the service:
    no special handling needed, it falls back exactly like any other LlmError and
    releases the budget reservation (point 2 of the c13 task)."""
    fake = FakeLlmClient(
        responses=[LlmContentFiltered("blocked", categories=frozenset({"jailbreak"}))]
    )
    r = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    assert r.status_code == 200, r.text
    review = r.json()["review"]
    assert review["source"] == "template" and review["fallback_reason"] == "llm_error"
    assert review["suggestions"] == [] and r.json()["status"] == "unavailable"
    b = _budget(engine)
    assert b["reserved_eur"] == 0 and b["spent_eur"] == 0
    (row,) = _rows(engine, "llm_call")
    assert row["validation_ok"] is None and row["input_tokens"] is None


def test_reserve_is_atomic_under_parallel_requests(setup_client, engine):
    """A20 at the budget level: budget for one, two parallel reservations, one succeeds."""
    barrier = threading.Barrier(2)
    results: list[bool] = []

    def go():
        with engine.begin() as c:
            barrier.wait()
            results.append(budget.reserve(c, Decimal(1), Decimal("1.5"), date(2026, 10, 13)))

    threads = [threading.Thread(target=go) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [False, True]
    assert _budget(engine)["reserved_eur"] == 1


class _BlockingClient:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0
        self.entered = threading.Event()
        self.release = threading.Event()

    def complete(self, system, messages, json_schema, max_tokens, temperature):
        self.calls += 1
        self.entered.set()
        assert self.release.wait(10)
        return LlmResult(self.text, 100, 50, 5, "fake-model")


def test_parallel_requests_one_dispatch(seeded, engine):
    """A20 / Review Focus 4: a second request (and a regenerate) while the first is in
    flight dispatches nothing and spends nothing."""
    llm = _BlockingClient(_valid(seeded))
    settings = _settings()
    out: dict = {}

    def first():
        out["first"] = service.generate_review(
            engine, llm, settings, OID, WEEK, False, datetime.now(UTC)
        )

    t = threading.Thread(target=first)
    t.start()
    assert llm.entered.wait(10)
    second = service.generate_review(engine, llm, settings, OID, WEEK, False, datetime.now(UTC))
    regen = service.generate_review(engine, llm, settings, OID, WEEK, True, datetime.now(UTC))
    llm.release.set()
    t.join()
    assert second["status"] == "in_progress" and regen["status"] == "in_progress"
    assert out["first"]["status"] == "ok"
    assert llm.calls == 1
    assert len(_rows(engine, "coach_review")) == 1
    b = _budget(engine)
    assert b["reserved_eur"] == 0 and b["spent_eur"] > 0


def test_second_regenerate_409(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded), _valid(seeded), _valid(seeded)])
    client = _make_client(engine, _settings(), fake)
    first = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    second = client.post(f"/coach/weeks/{WEEK}?regenerate=true")
    assert second.status_code == 200, second.text
    assert second.json()["review"]["generation_no"] == 2
    assert second.json()["review"]["id"] != first["id"]
    third = client.post(f"/coach/weeks/{WEEK}?regenerate=true")
    assert third.status_code == 409
    assert len(fake.calls) == 2
    assert client.get(f"/coach/weeks/{WEEK}").json()["review"]["generation_no"] == 2


def test_llm_call_has_no_text_by_default(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    (row,) = _rows(engine, "llm_call")
    assert row["prompt_text"] is None and row["response_text"] is None


def test_llm_call_text_when_enabled(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    _make_client(engine, _settings(coach_log_text=True), fake).post(f"/coach/weeks/{WEEK}")
    (row,) = _rows(engine, "llm_call")
    assert row["prompt_text"] and row["response_text"]


def test_feedback_and_ops_stats(seeded, engine):
    fake = FakeLlmClient(responses=[_invalid(seeded), _valid(seeded)])
    client = _make_client(engine, _settings(), fake)
    review = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    r = client.post(f"/coach/reviews/{review['id']}/feedback",
                    json={"suggestion_index": 0, "value": "up"})
    assert r.status_code == 201, r.text
    assert client.post(f"/coach/reviews/{review['id']}/feedback",
                       json={"suggestion_index": 5, "value": "up"}).status_code == 422
    assert client.post("/coach/reviews/99999/feedback",
                       json={"suggestion_index": 0, "value": "up"}).status_code == 404
    assert client.post(f"/coach/reviews/{review['id']}/feedback",
                       json={"suggestion_index": 0, "value": "meh"}).status_code == 422
    (fb,) = _rows(engine, "coach_feedback")
    assert fb["value"] == "up" and fb["data_generation"] == 1

    month = datetime.now(UTC).strftime("%Y-%m")
    ops = client.get(f"/coach/ops?month={month}")
    assert ops.status_code == 200, ops.text
    s = ops.json()
    assert s["calls"] == 2
    assert s["cap_eur"] == "2"
    assert s["spent_eur"] == "0"
    assert s["first_try_pass_rate"] == "0.00"
    assert s["fallback_rate"] == "0.00"
    assert s["p50_ms"] == 0 and s["p95_ms"] == 0
    assert client.get("/coach/ops?month=2026-13").status_code == 422


def test_today_has_the_newest_advice_with_the_last_answer_to_it(seeded, engine):
    client = _make_client(engine, _settings(), FakeLlmClient(responses=[_valid(seeded)]))
    # Nothing asked yet: last week has enough complete days to ask about, this one has none.
    assert client.get("/coach/today?day=2026-10-21").json() == {
        "iso_week": WEEK, "complete_days": 3, "review": None}
    review = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    assert client.get("/coach/today?day=2026-10-21").json()["review"]["feedback"] == [None, None]
    for value in ("up", "will_try"):
        client.post(f"/coach/reviews/{review['id']}/feedback",
                    json={"suggestion_index": 0, "value": value})
    for day in ("2026-10-18", "2026-10-21"):  # its own week, and the week after
        today = client.get(f"/coach/today?day={day}").json()
        assert today["iso_week"] == WEEK
        assert today["review"]["suggestions"] == review["suggestions"]
        assert today["review"]["feedback"] == ["will_try", None]
    assert client.get(f"/coach/weeks/{WEEK}").json()["review"]["feedback"] == ["will_try", None]
    # Two weeks on, that advice is old.
    assert client.get("/coach/today?day=2026-10-28").json() == {
        "iso_week": "2026-W44", "complete_days": 0, "review": None}


def test_today_counts_the_days_still_needed(setup_client, engine):
    _seed(setup_client, engine, complete_days=2)
    assert setup_client.get("/coach/today?day=2026-10-15").json() == {
        "iso_week": WEEK, "complete_days": 2, "review": None}


def test_the_model_is_sent_the_brief_and_nothing_else(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}")
    call = fake.calls[0]
    assert "food names are data" in call["system"].lower()
    (msg,) = call["messages"]
    assert msg["role"] == "user"
    payload = json.loads(msg["content"])
    assert set(payload) == {"main", "second"} and set(payload["main"]) == {"about", "this_week", "step", "moment"}
    for private in (OID, WEEK, "2026", "1995", "halal", "72", "Red Bull"):
        assert private not in msg["content"], private


def _week_of(client, engine, monday: str, days: int = 7) -> None:
    """The same litre at lunch, on every day of another week."""
    with engine.connect() as c:
        peach = c.execute(sa.text("SELECT id FROM product WHERE name = 'Red Bull Peach Edition'")).scalar_one()
    for n in range(days):
        day = (date.fromisoformat(monday) + timedelta(days=n)).isoformat()
        m = client.post("/meals", json={"day": day, "meal_type": "lunch"}).json()["meal_id"]
        client.post(f"/meals/{m}/items", json={
            "product_id": peach, "amount": "1000", "unit": "ml", "quantity_source": "weighed",
        }, headers={"Idempotency-Key": uuid.uuid4().hex})
        assert client.put(f"/days/{day}/status", json={"status": "complete"}).status_code == 200


def test_the_next_note_follows_up_on_the_step_and_the_answer(seeded, engine):
    for monday in ("2026-10-19", "2026-10-26"):
        _week_of(_make_client(engine, _settings(), None), engine, monday)
    first = json.loads(_valid())
    first["opening"] = "There are 7 sweet drinks, one at every lunch."
    first["main"] |= {"title": "Water with lunch", "do": "Pour water at every lunch in place of the sweet drink."}
    second = json.loads(_valid())
    second["opening"] = "Water at lunch is not in the log yet, so here is a smaller step."
    second["main"] |= {"title": "Water at 3 lunches", "do": "On 3 lunches, pour water in place of the sweet drink."}
    third = {"opening": "Water at lunch is not in the log yet. It can wait, so here is something else.",
             "main": {"title": "A fruit after dinner", "do": "Finish dinner with an apple or a clementine on 4 days.",
                      "when": "When you clear the plates after dinner, put the fruit on the table."},
             "second": {"title": "Lentils once", "do": "Put lentils, chickpeas or white beans on the table at 1 more meal."}}
    fake = FakeLlmClient(responses=[json.dumps(x) for x in (first, second, third)])
    client = _make_client(engine, _settings(), fake)
    review = client.post("/coach/weeks/2026-W43").json()["review"]
    client.post(f"/coach/reviews/{review['id']}/feedback", json={"suggestion_index": 0, "value": "will_try"})
    body = client.post("/coach/weeks/2026-W44").json()
    assert body["status"] == "ok", _rows(engine, "llm_call")[-1]["validation_errors"]
    sent = json.loads(fake.calls[1]["messages"][0]["content"])
    assert sent["last_step"]["result"] == "not in the log yet"
    assert sent["last_step"]["numbers"] == "7 drinks at lunch, against 7 the week before"
    assert sent["main"]["step"].startswith("water") and "3 lunches" in sent["main"]["step"]

    # "Not for me": asked again, the coach leaves the drinks alone and turns to the next subject.
    client.post(f"/coach/reviews/{body['review']['id']}/feedback", json={"suggestion_index": 0, "value": "down"})
    again = client.post("/coach/weeks/2026-W44?regenerate=true").json()
    assert again["status"] == "ok", _rows(engine, "llm_call")[-1]["validation_errors"]
    assert [s["topic"] for s in again["review"]["suggestions"]] == ["fruit_veg", "pulses"]


def test_a_clumsy_word_costs_a_retry_but_not_the_note(seeded, engine):
    clumsy = _valid().replace("put the water jug", "remember to put the water jug")
    fake = FakeLlmClient(responses=[clumsy, clumsy])
    body = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}").json()
    assert body["status"] == "ok" and len(fake.calls) == 2
    assert "remember" in fake.calls[1]["messages"][2]["content"]


def test_the_newest_note_is_the_one_shown(seeded, engine):
    """After a second question the log can change: the note about it is newer, whatever its number."""
    client = _make_client(engine, _settings(), FakeLlmClient(responses=[_valid()] * 3))
    client.post(f"/coach/weeks/{WEEK}")
    assert client.post(f"/coach/weeks/{WEEK}?regenerate=true").json()["review"]["generation_no"] == 2
    _week_of(client, engine, "2026-10-15", days=1)
    third = json.loads(_valid())
    third["opening"] = "There is a sweet drink at 4 lunches."
    client = _make_client(engine, _settings(), FakeLlmClient(responses=[json.dumps(third)]))
    newest = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    assert client.get(f"/coach/weeks/{WEEK}").json()["review"]["id"] == newest["id"]
    assert client.get("/coach/today?day=2026-10-18").json()["review"]["id"] == newest["id"]


def test_the_food_rules_stay_here_and_are_obeyed(seeded, engine):
    with engine.begin() as c:
        food_rules.put(c, {"halal": True, "no_pork": True, "no_alcohol": True, "allergens": [], "store": None}, 1)
    wine = _valid().replace("put the water jug on the table", "leave the wine in the cupboard")
    fake = FakeLlmClient(responses=[wine, _valid()])
    body = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}").json()
    assert body["status"] == "ok" and len(fake.calls) == 2
    assert "halal" not in json.dumps([fake.calls[0]["system"], fake.calls[0]["messages"]])
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM food_rules"))


def test_region_gate_serves_template_without_call(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    settings = _settings(coach_allow_global=False, azure_openai_deployment_type="global",
                         azure_openai_endpoint="https://example.invalid")
    client = _make_client(engine, settings, fake)
    r = client.post(f"/coach/weeks/{WEEK}")
    body = r.json()
    assert body["status"] == "unavailable" and body["review"]["suggestions"] == []
    assert body["review"]["source"] == "template"
    assert body["review"]["fallback_reason"] == "none"
    assert body["message"] == "AI suggestions are off: EU-only processing isn't available yet."
    assert fake.calls == [] and _budget(engine) is None
    assert client.get(f"/coach/weeks/{WEEK}").json()["message"] == body["message"]


def test_says_when_no_model_is_connected(seeded, engine):
    settings = _settings(coach_allow_global=False, azure_openai_endpoint="")
    body = _make_client(engine, settings, FakeLlmClient(responses=[])).post(
        f"/coach/weeks/{WEEK}").json()
    assert body["status"] == "unavailable"
    assert body["message"] == "No AI model is connected yet, so the coach cannot answer."


def test_asking_while_the_coach_is_off_uses_nothing_up(seeded, engine):
    off = _settings(coach_allow_global=False, azure_openai_endpoint="")
    nobody = FakeLlmClient(responses=[])
    assert _make_client(engine, off, nobody).post(f"/coach/weeks/{WEEK}").json()["status"] == "unavailable"

    # Connected now: a plain first question is answered, although the week was asked about.
    on = _make_client(engine, _settings(), FakeLlmClient(responses=[_valid(seeded), _valid(seeded)]))
    first = on.post(f"/coach/weeks/{WEEK}").json()
    assert first["status"] == "ok", first

    # Off again: the advice stays, and the second question is still there afterwards.
    refused = _make_client(engine, off, nobody).post(f"/coach/weeks/{WEEK}?regenerate=true").json()
    assert refused["status"] == "unavailable" and refused["message"] == service.NOT_CONNECTED
    assert refused["review"]["id"] == first["review"]["id"]
    assert on.get(f"/coach/weeks/{WEEK}").json()["review"]["id"] == first["review"]["id"]
    second = on.post(f"/coach/weeks/{WEEK}?regenerate=true")
    assert second.status_code == 200 and second.json()["review"]["generation_no"] == 2


def test_a_failed_second_answer_keeps_the_first(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded), _invalid(seeded), _invalid(seeded)])
    client = _make_client(engine, _settings(), fake)
    first = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    client.post(f"/coach/reviews/{first['id']}/feedback", json={"suggestion_index": 0, "value": "will_try"})
    failed = client.post(f"/coach/weeks/{WEEK}?regenerate=true").json()
    assert failed["status"] == "unavailable" and "accuracy checks" in failed["message"]
    for body in (failed, client.get(f"/coach/weeks/{WEEK}").json()):
        assert body["review"]["suggestions"] == first["suggestions"]
        assert body["review"]["feedback"][0] == "will_try"
    # That question was asked and paid for, so it counts.
    assert client.post(f"/coach/weeks/{WEEK}?regenerate=true").status_code == 409


def test_region_gate_open_for_datazone(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    settings = _settings(coach_allow_global=False, azure_openai_deployment_type="datazone")
    body = _make_client(engine, settings, fake).post(f"/coach/weeks/{WEEK}").json()
    assert body["review"]["source"] == "llm" and body["status"] == "ok"


def test_nothing_to_suggest_no_call(seeded, engine, monkeypatch):
    monkeypatch.setattr(service, "_coachable", lambda brief: False)
    fake = FakeLlmClient(responses=[_valid(seeded)])
    body = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}").json()
    assert body["status"] == "nothing_to_suggest" and body["message"]
    assert body["review"]["suggestions"] == []
    assert body["review"]["source"] == "template"
    assert body["review"]["fallback_reason"] == "none"
    assert fake.calls == []


def test_bad_week_422(setup_client, engine):
    client = _make_client(engine, _settings(), FakeLlmClient(responses=[]))
    assert client.post("/coach/weeks/2026-W99").status_code == 422
    assert client.get("/coach/weeks/nope").status_code == 422


def test_catalogue_names_bound_includes_uncited_mentions(seeded, engine):
    """An uncited catalogue product that the output names is passed to the validator."""
    with engine.connect() as c:
        names = service.catalogue_names_for(c, "Try Red Bull Peach Edition Zero instead")
    assert "Red Bull Peach Edition Zero" in names
    assert "Homemade crêpes" not in names


class _CostlyClient:
    """Returns ``text`` with real token counts (so cost > 0); runs ``hook`` first."""

    def __init__(self, text: str, hook=None) -> None:
        self.text, self.hook, self.calls = text, hook, 0

    def complete(self, system, messages, json_schema, max_tokens, temperature):
        self.calls += 1
        if self.hook:
            self.hook()
        return LlmResult(self.text, 1000, 500, 7, "fake-model")


def test_a_full_supermarket_does_not_silence_the_coach(seeded, engine):
    """Shop products carry everyday words as names; brands are still caught."""
    _catalogue(engine, [(n, b, Unit.G, {Nutrient.SUGARS: _p("1")}) for n, b in (
        ("The", None), ("2", None), ("Lunch bowl", "Sodebo"), ("Days", None), ("High Protein", "Zorvia"),
        ("Meal replacement", None))], more=True)
    assert {"meal", "day"} <= service.ordinary_words()  # the instructions say "meals" and "days"
    fake = FakeLlmClient(responses=[_valid(seeded)])
    body = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}").json()
    assert body["status"] == "ok", _rows(engine, "llm_call")[0]["validation_errors"]
    with engine.connect() as c:
        assert "Zorvia" in service.catalogue_names_for(c, "Try the one from Zorvia at lunch")


def test_foods_are_ordinary_words_and_brands_are_not(seeded, engine):
    """ "Pineapple juice" is a food anyone may name; only shop products must have been logged."""
    _catalogue(engine, [(n, b, Unit.G, {Nutrient.SUGARS: _p("1")}) for n, b in (
        ("Pineapple juice, from concentrate", None), ("Granini Pineapple Juice", "Granini"))], more=True)
    text = "Pour water in place of the pineapple juice at lunch"
    with engine.connect() as c:
        words, names = service.food_words(c), service.catalogue_names_for(c, text)
    assert {"pineapple", "juice"} <= words and "granini" not in words
    assert "Granini Pineapple Juice" in names and "Pineapple juice, from concentrate" not in names


def test_stale_placeholder_releases_its_reservation(seeded, engine, monkeypatch):
    settings = _settings()
    with engine.begin() as c:  # a prior reservation that must survive untouched
        budget.reserve(c, Decimal("0.25"), Decimal(2), datetime.now(UTC).date())
    prior = _budget(engine)["reserved_eur"]

    class Crash(BaseException):
        pass

    def crash(*a, **k):
        raise Crash

    # Simulate a worker dying mid-call: no abandon, no settle.
    monkeypatch.setattr(service, "_call_llm", crash)
    monkeypatch.setattr(service, "_abandon", lambda *a, **k: None)
    monkeypatch.setattr(service.budget, "settle", lambda *a, **k: None)
    with pytest.raises(Crash):
        service.generate_review(engine, FakeLlmClient([]), settings, OID, WEEK, False,
                                datetime.now(UTC))
    monkeypatch.undo()
    assert _budget(engine)["reserved_eur"] > prior
    (row,) = _rows(engine, "coach_review")
    assert row["prompt_version"] == "pending"
    with engine.begin() as c:
        c.execute(sa.text("UPDATE coach_review SET created_at = created_at - interval '3 minutes'"))

    # Reading says that it stopped, and changes nothing.
    for _ in range(2):
        assert service.get_review(engine, settings, WEEK)["status"] == "expired"
    assert _budget(engine)["reserved_eur"] > prior
    # Asking again is a first question: the crash used nothing up.
    fake = FakeLlmClient(responses=[_valid(seeded)])
    out = service.generate_review(engine, fake, settings, OID, WEEK, False, datetime.now(UTC))
    assert out["review"]["source"] == "llm" and out["review"]["generation_no"] == 1
    assert _budget(engine)["reserved_eur"] == prior
    assert len(_rows(engine, "coach_review")) == 1


def test_an_answer_that_comes_too_late_changes_nothing_but_the_bill(seeded, engine):
    """A slow worker is given up on, a second tab asks again, then the slow one finishes."""
    settings, other = _settings(), {}

    def meanwhile():
        with engine.begin() as c:
            c.execute(sa.text("UPDATE coach_review SET created_at = created_at - interval '3 minutes'"))
        other.update(service.generate_review(
            engine, _CostlyClient(_valid(seeded)), settings, OID, WEEK, False, datetime.now(UTC)))

    late = service.generate_review(
        engine, _CostlyClient(_valid(seeded), hook=meanwhile), settings, OID, WEEK, False, datetime.now(UTC))
    assert other["status"] == late["status"] == "ok" and late["review"]["id"] == other["review"]["id"]
    assert len(_rows(engine, "coach_review")) == 1
    b = _budget(engine)
    assert b["reserved_eur"] == 0 and b["spent_eur"] == 2 * (Decimal("0.001") + Decimal("0.001"))
    assert sorted(r["review_id"] is None for r in _rows(engine, "llm_call")) == [False, True]


# --- advice and what changed since ---------------------------------------------------------------


def _rules(engine, **some):
    with engine.begin() as c:
        food_rules.put(c, {"halal": False, "no_pork": False, "no_alcohol": False, "allergens": [], "store": None}
                       | some, 1)


@pytest.fixture
def no_rules_after(engine):
    yield
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM food_rules"))


def test_advice_from_before_an_allergy_is_not_shown_anywhere(seeded, engine, no_rules_after):
    client = _make_client(engine, _settings(), FakeLlmClient(responses=[_valid(seeded)] * 2))
    first = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    assert "rules" in first["fact_sheet"]
    _rules(engine, allergens=["milk"])
    for day in ("2026-10-18", "2026-10-21"):
        assert client.get(f"/coach/today?day={day}").json()["review"] is None
    shown = client.get(f"/coach/weeks/{WEEK}").json()
    assert shown["status"] == "outdated" and "review" not in shown and "food rules" in shown["message"]
    # The model being off does not bring the old advice back.
    off = _make_client(engine, _settings(coach_llm_enabled=False), FakeLlmClient(responses=[]))
    answer = off.post(f"/coach/weeks/{WEEK}").json()
    assert answer["status"] == "unavailable" and answer["review"]["suggestions"] == []
    # Asked again, the coach works under the new rules; the question before does not count.
    again = client.post(f"/coach/weeks/{WEEK}").json()["review"]
    assert again["generation_no"] == 1 and again["id"] != first["id"]
    assert client.get("/coach/today?day=2026-10-18").json()["review"]["id"] == again["id"]
    _rules(engine)  # an allergy taken away leaves the advice safe
    assert client.get("/coach/today?day=2026-10-18").json()["review"]["id"] == again["id"]


def test_advice_for_another_goal_is_not_shown(seeded, engine):
    client = _make_client(engine, _settings(), FakeLlmClient(responses=[_valid(seeded)]))
    client.post(f"/coach/weeks/{WEEK}")
    client.put("/profile", json={"sex": "female", "birth_year": 1995, "height_cm": "165", "activity": "1.375",
                                 "goal": "gain", "pace_pct_per_week": "0.5"})
    assert client.get(f"/coach/weeks/{WEEK}").json()["status"] == "outdated"
    assert client.get("/coach/today?day=2026-10-18").json()["review"] is None


def test_a_step_with_a_food_now_avoided_is_not_followed_up(seeded, engine, no_rules_after):
    for monday in ("2026-10-19", "2026-10-26"):
        _week_of(_make_client(engine, _settings(), None), engine, monday)
    first = json.loads(_valid())
    first["opening"] = "There are 7 sweet drinks, one at every lunch."
    fake = FakeLlmClient(responses=[json.dumps(first)] * 2)
    client = _make_client(engine, _settings(), fake)
    review = client.post("/coach/weeks/2026-W43").json()["review"]
    client.post(f"/coach/reviews/{review['id']}/feedback", json={"suggestion_index": 0, "value": "will_try"})
    _rules(engine, allergens=["nuts"])
    client.post("/coach/weeks/2026-W44")
    assert "last_step" not in json.loads(fake.calls[1]["messages"][0]["content"])


def test_the_coach_is_not_offered_to_a_child(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    client = _make_client(engine, _settings(), fake)
    client.put("/profile", json={"sex": "female", "birth_year": 2016, "height_cm": "135", "activity": "1.2",
                                 "goal": "lose", "pace_pct_per_week": "1"})
    for body in (client.post(f"/coach/weeks/{WEEK}").json(), client.get(f"/coach/weeks/{WEEK}").json()):
        assert body["status"] == "not_offered" and "adults" in body["message"]
    assert "adults" in client.get("/coach/today?day=2026-10-18").json()["message"] and fake.calls == []


def test_a_fact_turned_round_twice_is_told_in_the_apps_words(seeded, engine):
    wrong = _valid().replace("pour water in place of the sweet drink", "pour the sweet drink in place of water")
    fake = FakeLlmClient(responses=[wrong, wrong])
    body = _make_client(engine, _settings(), fake).post(f"/coach/weeks/{WEEK}").json()
    assert "other way round" in fake.calls[1]["messages"][2]["content"]
    assert body["review"]["suggestions"][0]["body"].startswith("Water, still or sparkling")
    assert "in place of the sweet drink" in body["review"]["suggestions"][0]["body"]


def test_partial_spend_recorded_when_later_step_raises(seeded, engine, monkeypatch):
    settings = _settings()
    llm = _CostlyClient(_valid(seeded))

    def boom(*a, **k):
        raise RuntimeError("validator crashed")

    monkeypatch.setattr(service.note, "check_note", boom)
    with pytest.raises(RuntimeError):
        service.generate_review(engine, llm, settings, OID, WEEK, False, datetime.now(UTC))
    expected = Decimal("0.001") + Decimal("0.001")  # 1000 in @0.001/1k + 500 out @0.002/1k
    b = _budget(engine)
    assert llm.calls == 1
    assert b["spent_eur"] == expected and b["reserved_eur"] == 0
    (row,) = _rows(engine, "coach_review")
    assert row["prompt_version"] == note.PROMPT_VERSION and row["fallback_reason"] == "llm_error"


def test_delete_all_during_call_409_and_nothing_stored(seeded, engine, tmp_path):
    from app.services.privacy import LEDGER_MARKER, delete_all_data

    (tmp_path / LEDGER_MARKER).touch()
    llm = _CostlyClient(
        _valid(seeded), hook=lambda: delete_all_data(engine, OID, tmp_path / "ledger.jsonl")
    )
    r = _make_client(engine, _settings(), llm).post(f"/coach/weeks/{WEEK}")
    assert r.status_code == 409, r.text
    assert llm.calls == 1
    assert _rows(engine, "coach_review") == [] and _rows(engine, "llm_call") == []
    b = _budget(engine)
    assert b["reserved_eur"] == 0 and b["spent_eur"] > 0


@pytest.mark.parametrize("price", [
    {"coach_price_in_per_1k": Decimal(0)},
    {"coach_price_out_per_1k": Decimal(0)},
    {"coach_price_in_per_1k": Decimal("-0.001")},
])
def test_unset_prices_refuse_llm_and_fall_back(seeded, engine, caplog, price):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    with caplog.at_level("WARNING", logger="app.coach.service"):
        r = _make_client(engine, _settings(**price), fake).post(f"/coach/weeks/{WEEK}")
    review = r.json()["review"]
    assert review["source"] == "template" and review["fallback_reason"] == "budget"
    assert fake.calls == []
    assert _rows(engine, "llm_call") == []
    assert any("price" in rec.getMessage() for rec in caplog.records)


def test_llm_disabled_serves_template(seeded, engine):
    fake = FakeLlmClient(responses=[_valid(seeded)])
    settings = _settings(coach_llm_enabled=False)
    body = _make_client(engine, settings, fake).post(f"/coach/weeks/{WEEK}").json()
    assert body["status"] == "unavailable" and body["review"]["suggestions"] == []
    assert body["message"] == "AI suggestions are switched off."
    assert fake.calls == [] and _budget(engine) is None
