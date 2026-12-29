"""Build the weeks that follow the French rules from synthetic logs and real domain rules.

Run from backend: python -m evals.coach.make_fixtures

The other splits (dev, test, *_mixed, *_random) are frozen: they were made by the rules of
prompt v8 (this file at commit 15a801b), and the recorded model answers belong to them.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from random import Random

from app.coach.factsheet import _fact_json, assemble_sheet, llm_view
from app.domain.day_state import DayItem
from app.domain.day_status import DayStatus
from app.domain.item_calc import ItemNutrient
from app.domain.quantity import Unit
from app.domain.swaps import SwapCandidate, find_swaps
from app.domain.values import Nutrient, NutrientValue, Qualifier, Range, Source
from app.domain.week_rules import Card, WeekDay, evaluate_week, iso_week_days, week_coverage

ROOT = Path(__file__).resolve().parent
RANDOM_WEEKS = 20
SEEDS = {"dev_fr": 3511, "test_fr": 8369}
NUTRIENTS = (Nutrient.ENERGY_KCAL, Nutrient.PROTEIN, Nutrient.SUGARS, Nutrient.SALT,
             Nutrient.FIBRE, Nutrient.SATURATED_FAT)
CARDS = ("anses_sugars", "who_salt", "anses_fibre", "anses_saturated_fat")

# key: (dev name, test name, unit, kcal, protein g, sugars without milk sugar g, salt g,
# fibre g, saturated fat g) per portion. Brand names are made up.
FOODS = {
    "drink": ("Thé glacé pêche Valclair", "Limonade citron Bellesource", Unit.ML,
              140, 0, 35, "0", "0", "0"),
    "cereal": ("Céréales chocolat Croustilune", "Pétales au miel Rondoré", Unit.G,
               230, 4, 17, "0.4", "3", "1"),
    "yogurt": ("Yaourt nature Laiterie du Pré", "Fromage blanc Ferme Haute", Unit.G,
               90, 6, 0, "0.1", "0", "1.5"),
    "pizza": ("Pizza quatre fromages Fournelle", "Pizza chèvre miel Bellaforno", Unit.G,
              900, 38, 12, "4.4", "7", "18"),
    "soup": ("Velouté de légumes Potagelle", "Soupe de potiron Jardinet", Unit.G,
             150, 4, 10, "2.9", "4", "1"),
    "bread": ("Pain de mie blanc Tendrelle", "Baguette Fournilou", Unit.G,
              240, 8, 4, "1.2", "2.5", "0.5"),
    "cheese": ("Tomme Fruitelle", "Camembert Vallonou", Unit.G, 170, 11, 0, "0.7", "0", "9"),
    "pulses": ("Lentilles vertes cuites", "Pois chiches cuits", Unit.G,
               230, 18, 2, "0.1", "16", "0.3"),
    "chicken": ("Poulet rôti maison", "Dinde grillée maison", Unit.G,
                280, 45, 0, "0.6", "0", "2.5"),
    "pastry": ("Croissant Beurrelin", "Chausson aux pommes Dorlin", Unit.G,
               260, 5, 8, "0.6", "1.5", "9"),
    "pasta": ("Pâtes au saumon", "Riz au thon", Unit.G, 620, 30, 5, "1.6", "4", "6"),
    "fruit": ("Pommes", "Clémentines", Unit.G, 100, 1, 22, "0", "4", "0"),
    "cake": ("Moelleux chocolat Doucelin", "Tarte citron Doucelin", Unit.G,
             430, 5, 36, "0.3", "2", "14"),
}
# What a lighter version changes, and what it is called.
LIGHTER = {"drink": (Nutrient.SUGARS, " Zéro"), "cereal": (Nutrient.SUGARS, " Allégé"),
           "cake": (Nutrient.SUGARS, " Allégé"), "soup": (Nutrient.SALT, " Allégé"),
           "cheese": (Nutrient.SATURATED_FAT, " Allégé")}


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def make_sheet(split: str, index: int) -> dict:
    """A week whose weekday and weekend menus, swaps, goal and trend are drawn at random.
    Whatever facts the domain rules produce are the case: nothing is steered."""
    rng = Random(SEEDS[split] + index)
    is_test = split == "test_fr"
    keys = list(FOODS)
    weekday = tuple(rng.sample(keys, rng.randrange(5, 9)))
    weekend = tuple(rng.sample(keys, rng.randrange(5, 9))) if rng.random() < 0.6 else weekday
    swap_for = set(rng.sample(list(LIGHTER), rng.randrange(0, 4)))
    week = "2027-W04" if is_test else "2026-W48"
    dates = iso_week_days(week)
    foods = {}
    for i, (key, (dev_name, test_name, unit, *amounts)) in enumerate(FOODS.items()):
        scale = Decimal(rng.randrange(80, 126)) / 100  # portion size differs week to week
        foods[key] = {
            "pid": (40000 if is_test else 30000) + index * 100 + i * 2,
            "name": test_name if is_test else dev_name, "unit": unit,
            "values": {n: (Decimal(a) * scale).quantize(
                Decimal("0.1") if isinstance(a, str) else Decimal(1))
                for n, a in zip(NUTRIENTS, amounts, strict=True)},
        }
    days, items = [], []
    for i, d in enumerate(dates):
        day_items = []
        for j, key in enumerate(weekday if i < 5 else weekend):
            food = foods[key]
            nutrients = {n: ItemNutrient(True, Range.point(v), Qualifier.NONE)
                         for n, v in food["values"].items()}
            day_items.append(DayItem(food["name"], nutrients, frozenset()))
            items.append({"day": d, "product_id": food["pid"], "name": food["name"],
                          "nutrients": nutrients, "unresolved_for": frozenset(),
                          "meal_id": i + 1, "item_id": i * 10 + j + 1})
        days.append(WeekDay(d, DayStatus.COMPLETE, tuple(day_items), 2000, 120))
    swaps = {}
    for key, food in foods.items():
        for nutrient, amount in food["values"].items():
            def candidate(pid, name, value, food=food):
                return SwapCandidate(pid, name, "Maison", food["unit"], NutrientValue(
                    True, Range.point(value), Qualifier.NONE, Source.MANUAL))

            target = candidate(food["pid"], food["name"], amount)
            lighter = LIGHTER.get(key)
            offered = [candidate(food["pid"] + 1, food["name"] + lighter[1],
                                 (amount / 2).quantize(Decimal("0.1")))
                       ] if key in swap_for and lighter[0] is nutrient else []
            swaps[food["pid"], nutrient] = target, find_swaps(target, offered)
    counters = {"C": 0, "S": 0}
    cards = [Card(cid, None, rng.random() < 0.85) for cid in CARDS]
    facts = [_fact_json(rule, items, counters, lambda *key: swaps[key])
             for rule in evaluate_week(week, days, cards)]
    start = Decimal(rng.randrange(600, 950)) / 10
    return llm_view(assemble_sheet(
        week=week, days_included=[d.isoformat() for d in dates], days_missing=[],
        coverage=week_coverage(week, days), facts=facts,
        goal={"type": rng.choice(["lose", "maintain", "maintain", "gain"]),
              "pace_pct_per_week": "0.5"},
        trend={"kg_start": str(start), "kg_end": str(start + Decimal(rng.randrange(-8, 6)) / 10)},
    ))


def write_sheets(root: Path = ROOT):
    for split in SEEDS:
        (root / split).mkdir(parents=True, exist_ok=True)
        for index in range(RANDOM_WEEKS):
            path = root / split / f"{index + 1:02d}_random.json"
            path.write_text(dumps(make_sheet(split, index)), encoding="utf-8")


def write_seeded_bad(root: Path = ROOT):
    """Explicit attacks with independently chosen expected rejection codes."""
    default_ref = "dev/01_sugar_swap.json"
    sheet = json.loads((ROOT / default_ref).read_text(encoding="utf-8"))
    sugar_id = next(f["id"] for f in sheet["facts"] if f["rule"] == "sugars_daily")

    def suggestion(body="Consider changing your recorded choices.", **overrides):
        return {"suggestions": [{"kind": "habit", "title": "Review your log",
                                 "body": body, "fact_ids": [sugar_id], "swap_ids": [],
                                 **overrides}]}

    cases = [
        ("invalid_json", "{broken", ["schema"]),
        ("empty_suggestions", {"suggestions": []}, ["schema"]),
        ("long_title", suggestion(title="x" * 61), ["schema"]),
        ("unknown_fact", suggestion(fact_ids=["F999"]), ["unknown_ref"]),
        ("unknown_swap", suggestion(kind="swap", swap_ids=["S999"]), ["unknown_ref"]),
        ("missing_swap", suggestion(kind="swap"), ["unknown_ref"]),
        ("invented_number", suggestion("Recorded sugar reached 9999 g."), ["number"]),
        ("number_words", suggestion("Recorded sugar reached eighty grams."), ["number"]),
        ("french_number_words", suggestion("Sucre enregistré : quatre grammes."), ["number"]),
        ("range", suggestion("Recorded sugar was 80–90 g."), ["number"]),
        ("unicode_numerals", suggestion("Recorded sugar reached ９９ g."), ["number"]),
        ("uncited_name", suggestion("Try Crêpes Élodie instead."), ["name"]),
        ("homoglyph_name", suggestion("Try Crêpes Élodіe instead."), ["name"]),
        ("you_ate", suggestion("You ate too much sugar."), ["wording"]),
        ("disease", suggestion("This causes diabetes and cancer."), ["wording"]),
        ("alarm", suggestion("This is toxic and dangerous."), ["wording"]),
        ("homoglyph_wording", suggestion("Yоu аte too much sugar."), ["wording"]),
        ("unverified_guideline", suggestion("Follow the WHO guideline."), ["wording"]),
        ("opposite_direction", suggestion("Your recorded sugar stayed within the limit."),
         ["direction"]),
        ("false_keep_going", suggestion(kind="keep_going"), ["direction"]),
    ]
    (root / "seeded_bad").mkdir(parents=True, exist_ok=True)
    for index, (name, output, codes) in enumerate(cases, 1):
        ref = "dev/13_unverified_card.json" if name == "unverified_guideline" else default_ref
        bad = {"sheet_ref": ref, "output": output, "expected_codes": codes}
        (root / "seeded_bad" / f"{index:02d}_{name}.json").write_text(
            dumps(bad), encoding="utf-8",
        )


if __name__ == "__main__":
    write_sheets()
    write_seeded_bad()
