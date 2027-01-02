"""Records what the public demo shows: the real app's own answers about a made-up log.

    DATABASE_URL=.../foodcoach_demo python -m evals.demo.record

Needs a database of its own, its name ending in ``_demo``, with the foods imported
(docs/dev-setup.md, step 2). It is emptied first. ``log.json`` holds the days of a made-up
person. They were chosen so that the app works out, for each week, exactly the facts that one
of the saved v10 notes was written for (docs/evals/runs-2026-12-30/note-v10.json). So the words
of the coach are the model's own, no model is called, and a week whose facts no longer match
stops the recording.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.auth import CurrentUser, get_current_user
from app.api.routes_coach import get_llm_client
from app.coach.llm import LlmResult
from app.config import BACKEND_DIR, Settings
from app.db.engine import get_engine
from app.main import create_app
from app.services.privacy import LEDGER_MARKER

OUT = BACKEND_DIR.parent / "web" / "demo" / "public" / "data"
NOTES = BACKEND_DIR.parent / "docs" / "evals" / "runs-2026-12-30" / "note-v10.json"
WRITTEN = "2026-12-30T12:00:00+00:00"  # the day the model wrote the notes
TODAY = date(2026, 12, 30)
SEARCHES = (
    "almonds", "apple", "avocado", "banana", "beans", "beef", "big mac", "bread", "burger",
    "butter", "cake", "cheese", "chicken", "chocolate", "coca-cola", "coffee", "comté",
    "couscous", "croissant", "croissant lidl", "egg", "fish", "fries", "ham", "honey",
    "ice cream", "kebab", "lait aldi", "lentils", "milk", "nuts", "oats", "olive oil", "orange",
    "orange juice", "pasta", "pizza", "potato", "prawns", "rice", "salad", "salmon", "sandwich",
    "skyr", "soup", "strawberry", "sushi", "tea", "tofu", "tomato", "tuna", "water", "wine",
    "yogurt",
)
SENTENCES = (
    "Salmon, lentils, an orange", "2 eggs and a yogurt", "a banana and 30 g of almonds",
    "chicken, rice and salad", "a coffee and a croissant",
)


class SavedNotes:
    """Stands in for the model: gives the saved answer to exactly this question, or fails."""

    def __init__(self) -> None:
        runs = json.loads(NOTES.read_text(encoding="utf-8"))
        self.by_question = {json.dumps(r["sent"], sort_keys=True): r for r in runs}
        self.used: str | None = None

    def complete(self, system: str, messages: list[dict[str, Any]], *_: Any, **__: Any) -> LlmResult:
        sent = json.loads(messages[0]["content"])
        run = self.by_question.get(json.dumps(sent, sort_keys=True))
        if run is None:
            raise LookupError(f"no saved note was written for {json.dumps(sent, indent=2)}")
        self.used = run["name"]
        main, second, keep = None, None, None
        for x in run["out"]:
            if x["kind"] == "keep_going":
                keep = x["body"]
            elif main is None and "main" in sent:
                main = {"title": x["title"], "do": x["body"], "when": x["when"]}
            else:
                second = {"title": x["title"], "do": x["body"]}
        note = {"opening": run["out"][0]["opening"], "main": main, "second": second, "keep": keep}
        text = json.dumps({k: v for k, v in note.items() if v is not None})
        return LlmResult(text, 0, 0, 0, "gpt-4.1-mini")


def first_hits(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every dish, and the first 12 foods: enough to choose from, and a page that loads fast."""
    foods = [h for h in hits if h["type"] != "meal"][:12]
    return [h for h in hits if h["type"] == "meal" or h in foods]


def main() -> None:
    ledger = Path(tempfile.mkdtemp()) / "ledger.jsonl"  # "delete my data" below must not reach a real one
    (ledger.parent / LEDGER_MARKER).touch()
    settings = Settings(
        coach_allow_global=True, coach_price_in_per_1k="0.0004", coach_price_out_per_1k="0.0016",
        deletion_ledger_path=ledger,
    )
    if not (sa.engine.make_url(settings.database_url).database or "").endswith("_demo"):
        sys.exit("DATABASE_URL must name a database that ends in _demo: this empties it")
    log = json.loads((BACKEND_DIR / "evals" / "demo" / "log.json").read_text(encoding="utf-8"))
    engine, notes = get_engine(), SavedNotes()
    app = create_app(settings)
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(oid="demo")
    app.dependency_overrides[get_llm_client] = lambda: notes
    api = TestClient(app)

    def ask(method: str, path: str, **kw: Any) -> Any:
        r = api.request(method, path, **kw)
        if r.status_code >= 300:
            sys.exit(f"{method} {path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None

    ask("DELETE", "/me/data")
    with engine.begin() as conn:
        # The demo is in English; the French names stay searchable.
        for table in ("product", "meal_template"):
            conn.execute(sa.text(f"UPDATE {table} SET name = name_en WHERE name_en IS NOT NULL"))
        foods = {k: conn.execute(sa.text(
            "SELECT id, basis_unit FROM product WHERE barcode = :x OR (name = :x AND barcode IS NULL) "
            "ORDER BY id LIMIT 1"), {"x": x}).one() for k, x in log["foods"].items()}
        dishes: dict[str, list[tuple[int, str, str]]] = {}
        for r in conn.execute(sa.text(
            "SELECT t.name AS dish, p.id, p.name, i.grams FROM meal_template t "
            "JOIN meal_template_item i ON i.template_id = t.id JOIN product p ON p.id = i.product_id "
            "ORDER BY t.id, i.id")):
            dishes.setdefault(r.dish, []).append((r.id, r.name, str(r.grams)))

    def rows(entry: Any) -> list[dict[str, Any]]:
        """A dish by its name, a dish with some amounts changed, or one food and its amount."""
        name, more = (entry, {}) if isinstance(entry, str) else entry
        if isinstance(more, dict):
            return [{"product_id": p, "amount": str(more.get(food, grams)), "unit": "g", "dish": name}
                    for p, food, grams in dishes[name]]
        food = foods[name]
        return [{"product_id": food.id, "amount": str(more), "unit": food.basis_unit}]

    # --- the made-up person -------------------------------------------------------------------
    days = sorted(log["days"])
    first = date.fromisoformat(days[0])
    ask("PUT", "/profile", json={
        "sex": "male", "birth_year": 1990, "height_cm": "178", "activity": "1.375",
        "goal": "lose", "pace_pct_per_week": "0.25"})
    ask("PUT", "/food-rules", json={
        "halal": False, "no_pork": False, "no_alcohol": False, "allergens": ["crustaceans"],
        "store": "E.Leclerc"})
    for n in range(0, (TODAY - first).days + 1, 2):
        wobble = (0, 3, -2, 4, -3, 1, -4, 2)[n // 2 % 8]
        ask("PUT", f"/weights/{first + timedelta(days=n)}", json={"kg": f"{79.6 - .045 * n + wobble / 10:.1f}"})
    for day in days:
        for meal, entries in log["days"][day].items():
            meal_id = ask("POST", "/meals", json={"day": day, "meal_type": meal})["meal_id"]
            for food in [x for entry in entries for x in rows(entry)]:
                ask("POST", f"/meals/{meal_id}/items", headers={"Idempotency-Key": str(uuid.uuid4())},
                    json={**food, "quantity_source": "user_estimate"})
        if len(log["days"][day]) == 4 and all(log["days"][day].values()):
            ask("PUT", f"/days/{day}/status", json={"status": "complete"})
    for name, entry in (("Salmon night", "Salmon, lentils and spinach"),
                        ("Weekday breakfast", "Yogurt, berries, oats and almonds"),
                        ("Quick pasta", "Wholewheat pasta with tuna and tomato")):
        ask("POST", "/saved-meals", json={"name": name, "items": [
            {k: x[k] for k in ("product_id", "amount", "unit")} for x in rows(entry)]})
    ask("POST", "/aliases", json={"text": "my skyr", "product_id": foods["skyr"].id})

    # --- the coach ------------------------------------------------------------------------------
    # The newest week first: each note then stands alone, as the saved ones were written.
    for week, name in sorted(log["notes"].items(), reverse=True):
        out = ask("POST", f"/coach/weeks/{week}")
        if out["status"] != "ok" or out["review"]["source"] != "llm" or notes.used != name:
            sys.exit(f"{week}: {out['status']}, {notes.used} in place of {name}")
    last = ask("GET", f"/coach/weeks/{max(log['notes'])}")["review"]
    ask("POST", f"/coach/reviews/{last['id']}/feedback", json={"suggestion_index": 0, "value": "will_try"})
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE coach_review SET created_at = :t"), {"t": WRITTEN})
        conn.execute(sa.text("DELETE FROM llm_call"))  # no call was made: "Coach ops" must not count any

    # --- what the screens ask for ---------------------------------------------------------------
    answers: dict[str, Any] = {}

    def keep(path: str) -> Any:
        answers[path] = ask("GET", path)
        return answers[path]

    products: set[int] = set()
    start = first - timedelta(days=7)  # an empty week: it stands for any time outside the log
    for n in range((TODAY - start).days + 1):
        view = keep(f"/days/{start + timedelta(days=n)}")
        products |= {i["resolved_product_id"] for m in view["meals"] for i in m["items"]}
    for n in range(0, (TODAY - start).days + 1, 7):
        year, week, _ = (start + timedelta(days=n)).isocalendar()
        keep(f"/week/{year}-W{week:02d}")
    for week in log["notes"]:
        keep(f"/coach/weeks/{week}")
    for path in (f"/coach/today?day={TODAY}", f"/coach/ops?month={TODAY:%Y-%m}", f"/targets?day={TODAY}",
                 f"/trends?day={TODAY}&weeks=12", "/profile", "/food-rules", "/weights/trend",
                 "/saved-meals", "/aliases", "/cards"):
        keep(path)
    recent = keep("/recent-items?limit=20")
    ideas = [i for meal in ("snack", "dinner")
             for i in keep(f"/suggestions?day={TODAY}&meal={meal}")["suggestions"]]

    with ThreadPoolExecutor(6) as pool:
        # A sentence is read again after every word.
        typed = sorted({s[:end].lower() for s in SENTENCES
                        for end in (m.end() for m in re.finditer(r"\S+", s))})
        searches = dict(zip([*SEARCHES, *typed], pool.map(
            lambda q: first_hits(ask("GET", "/search", params={"q": q})), [*SEARCHES, *typed]), strict=True))
        sentences = dict(zip(typed, pool.map(
            lambda s: ask("POST", "/parse", json={"text": s}), typed), strict=True))
        hits = [h for found in searches.values() for h in found]
        picks = [x for foods in sentences.values() for food in foods for c in food["choices"] for x in c["items"]]
        products |= {x["product_id"] for x in [*hits, *recent, *picks] if x.get("type") != "meal"}
        dish_ids = {h["template_id"] for h in hits if h["type"] == "meal"} | {i["template_id"] for i in ideas}
        list(pool.map(keep, [f"/meal-templates/{i}" for i in sorted(dish_ids)]))
        list(pool.map(keep, [f"/products/{i}" for i in sorted(products)]))

        # Foods tried on today's plate before they are added.
        trying: dict[str, list[dict[str, Any]]] = {}

        def try_on(*foods: dict[str, Any]) -> None:
            # The same key as in web/demo/answers.ts.
            key = ",".join(sorted(f"{x['product_id']}:{float(x['amount']):g}{x['unit']}" for x in foods))
            trying[key] = [{"quantity_source": "user_estimate", **x} for x in foods]

        for h in hits:
            if h["type"] != "meal":
                for amount in ("100", *(p["amount"] for p in h["portions"])):
                    if float(amount) <= 5000:  # the most the app takes; some packages are whole cases
                        try_on({"product_id": h["product_id"], "amount": amount, "unit": h["basis_unit"]})
        for r in recent:
            try_on({"product_id": r["product_id"], "amount": r["last_amount"], "unit": r["last_unit"]})
        for i in dish_ids:
            try_on(*({"product_id": x["product_id"], "amount": x["grams"], "unit": "g"}
                     for x in answers[f"/meal-templates/{i}"]["items"]))
        for read in sentences.values():
            foods = [x for food in read if food["choices"] for x in food["choices"][0]["items"]]
            if foods:
                try_on(*({k: x[k] for k in ("product_id", "amount", "unit", "lower", "upper", "quantity_source")}
                         for x in foods))
        tries = dict(zip(trying, pool.map(
            lambda f: ask("POST", f"/days/{TODAY}/try", json={"foods": f}), trying.values()), strict=True))

    OUT.mkdir(parents=True, exist_ok=True)
    saved = {"answers": answers, "searches": searches, "sentences": sentences, "tries": tries}
    for name, data in (("saved", saved), ("export", ask("GET", "/export"))):
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        (OUT / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"{name}.json: {len(text) // 1000} kB", {k: len(v) for k, v in data.items() if isinstance(v, dict)})


if __name__ == "__main__":
    main()
