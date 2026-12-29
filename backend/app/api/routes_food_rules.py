"""The user's food rules (France-first design): halal, pork, alcohol, allergies, usual store."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.auth import get_current_user
from app.api.routes_products import ConnDep, UserDep
from app.domain.food_rules import ALLERGENS
from app.services import food_rules
from app.services.privacy import require_generation

router = APIRouter(dependencies=[Depends(get_current_user)])

_OPTIONS = [{"id": tag, "label": label} for tag, (label, _) in ALLERGENS.items()]


class FoodRulesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    halal: bool
    no_pork: bool
    no_alcohol: bool
    allergens: list[str]
    store: Annotated[str | None, Field(max_length=60)] = None

    @field_validator("allergens")
    @classmethod
    def _known(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(ALLERGENS))
        if unknown:
            raise ValueError(f"unknown allergens: {', '.join(unknown)}")
        return sorted(set(value))

    @field_validator("store")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


@router.get("/food-rules")
def get_food_rules(conn: ConnDep = None) -> dict[str, Any]:
    return {**food_rules.get(conn), "options": _OPTIONS}


@router.put("/food-rules")
def put_food_rules(body: FoodRulesIn, conn: ConnDep = None, user: UserDep = None) -> dict[str, Any]:
    generation = require_generation(conn, user.oid)
    return {**food_rules.put(conn, body.model_dump(), generation), "options": _OPTIONS}
