"""Profile and targets (Task 7 domain, Task 14 persistence).

Table definitions mirror migration ``0004_body_saved`` and live in their own MetaData.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from app.domain.day_state import DayItem, day_nutrient_state
from app.domain.day_status import DayStatus
from app.domain.energy_learned import FORMULA_SD, Learned, learn, window
from app.domain.targets import (
    PROTEIN_PER_KG,
    PROTEIN_REFERENCE_PER_KG,
    Profile,
    Targets,
    compute_targets,
    is_minor,
    resting_kcal,
)
from app.domain.values import Nutrient
from app.services.logging import day_table, meal, meal_item, nutrients_from_json
from app.services.weights import put_weight, trend_on, usable_between

metadata = sa.MetaData()

profile_table = sa.Table(
    "profile",
    metadata,
    sa.Column("singleton", sa.Boolean, primary_key=True),
    sa.Column("sex", sa.Text, nullable=False),
    sa.Column("birth_year", sa.Integer, nullable=False),
    sa.Column("height_cm", sa.Numeric(asdecimal=True), nullable=False),
    sa.Column("activity", sa.Numeric(asdecimal=True), nullable=False),
    sa.Column("goal", sa.Text, nullable=False),
    sa.Column("pace_pct_per_week", sa.Numeric(asdecimal=True), nullable=False),
    sa.Column("data_generation", sa.Integer, nullable=False),
)


class ProfileError(Exception):
    """An error with an HTTP status and a detail message."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _row_to_profile(row: Any) -> Profile:
    return Profile(
        sex=row.sex,
        birth_year=row.birth_year,
        height_cm=row.height_cm,
        activity=row.activity,
        goal=row.goal,
        pace_pct_per_week=row.pace_pct_per_week,
    )


def get_profile(conn: Connection) -> dict[str, Any] | None:
    row = conn.execute(sa.select(profile_table)).mappings().first()
    if row is None:
        return None
    return {
        "sex": row["sex"],
        "birth_year": row["birth_year"],
        "height_cm": str(row["height_cm"]),
        "activity": str(row["activity"]),
        "goal": row["goal"],
        "pace_pct_per_week": str(row["pace_pct_per_week"]),
    }


def put_profile(
    conn: Connection,
    sex: str,
    birth_year: int,
    height_cm: Decimal,
    activity: Decimal,
    goal: str,
    pace_pct_per_week: Decimal,
    generation: int,
    weight: tuple[date, Decimal] | None = None,
) -> dict[str, Any]:
    """``weight`` is today's weigh-in, saved with the profile or not at all."""
    if weight is not None:
        put_weight(conn, *weight, True, generation)
    values = {
        "singleton": True,
        "sex": sex,
        "birth_year": birth_year,
        "height_cm": height_cm,
        "activity": activity,
        "goal": goal,
        "pace_pct_per_week": pace_pct_per_week,
        "data_generation": generation,
    }
    conn.execute(
        pg_insert(profile_table)
        .values(**values)
        .on_conflict_do_update(index_elements=[profile_table.c.singleton], set_=values)
    )
    return get_profile(conn)  # type: ignore[return-value]


def _daily_kcal(conn: Connection, first: date, last: date) -> dict[date, Decimal]:
    """Logged energy of each complete day whose every food has a known, bounded energy."""
    rows = conn.execute(
        sa.select(meal.c.day, meal_item.c.nutrients)
        .join(meal, meal.c.id == meal_item.c.meal_id)
        .join(day_table, day_table.c.day == meal.c.day)
        .where(
            meal.c.day.between(first, last), day_table.c.status == DayStatus.COMPLETE.value
        )
    )
    days: dict[date, list[DayItem]] = {}
    for r in rows:
        days.setdefault(r.day, []).append(DayItem("", nutrients_from_json(r.nutrients)))
    out: dict[date, Decimal] = {}
    for d, items in days.items():
        state = day_nutrient_state(items, Nutrient.ENERGY_KCAL, True)
        total = state.recorded
        if state.fields_complete and total.upper is not None:
            out[d] = (total.lower + total.upper) / 2
    return out


def _learned(conn: Connection, profile: Profile, trend_kg: Decimal, day: date) -> Learned:
    first, last = window(day)
    resting = resting_kcal(profile, trend_kg, day)
    return learn(
        resting * profile.activity, resting, _daily_kcal(conn, first, last),
        usable_between(conn, first, last),
    )


def for_minor(conn: Connection, day: date) -> bool:
    """Is the saved profile that of someone the adult references do not fit?"""
    birth_year = conn.execute(sa.select(profile_table.c.birth_year)).scalar_one_or_none()
    return birth_year is not None and is_minor(birth_year, day)


def get_targets(conn: Connection, day: date) -> dict[str, Any]:
    """``kcal`` is None when it is withheld, and ``withheld`` says why."""
    row = conn.execute(sa.select(profile_table)).mappings().first()
    if row is None:
        raise ProfileError(404, "no profile set")
    trend_kg = trend_on(conn, day)
    if trend_kg is None:
        raise ProfileError(404, "no weight entry")
    profile = _row_to_profile(row)
    learned = _learned(conn, profile, trend_kg, day)
    targets: Targets = compute_targets(
        profile, trend_kg, day, learned.maintenance if learned.used else None
    )
    out: dict[str, Any] = {
        "maintenance_kcal": targets.maintenance_kcal,
        "kcal": targets.kcal,
        "protein_g": targets.protein_g,
        "withheld": targets.withheld,
        "floor": targets.floor,
    }
    if targets.maintenance_kcal is None:
        return out
    return {
        **out,
        "protein_per_kg": str(PROTEIN_PER_KG),
        "protein_reference_g": round(PROTEIN_REFERENCE_PER_KG * trend_kg),
        "learned": {
            "used": learned.used,
            "logged_days": learned.logged_days,
            "weigh_ins": learned.weigh_ins,
            "plus_minus_kcal": int(round(learned.sd, -1)),
            "formula_kcal": compute_targets(profile, trend_kg, day).maintenance_kcal,
            "formula_plus_minus_kcal": int(FORMULA_SD),
        },
    }
