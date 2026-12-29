"""France-first: food facts per product, the user's food rules, French reference cards.

Revision ID: 0009_france_first
Revises: 0008_meal_template_product_index
Create Date: 2026-12-29
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "0009_france_first"
down_revision: str | None = "0008_meal_template_product_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RETRIEVED = date(2026, 12, 29)
_URL = (
    "https://www.cerin.org/articles/"
    "references-nutritionnelles-proteines-lipides-glucides-fibres-adultes-personnes-agees/"
)
_TITLE = "ANSES reference values for adults (2016), as summarised by CERIN"
# Created unverified, like every card: the user verifies each one in the app.
_CARDS = [
    {
        "id": "anses_sugars",
        "quote": "L'Anses recommande un maximum de 100g de sucres totaux par jour (hors lactose).",
        "threshold": Decimal(100), "unit": "g/day",
        "notes": (
            "Counts the sugar in fruit; does not count milk sugars. The ANSES page itself "
            "(https://www.anses.fr/fr/content/sucres-dans-lalimentation) excludes both lactose "
            "and galactose, and so does the app."
        ),
    },
    {
        "id": "anses_fibre",
        "quote": (
            "Chez l'adulte, l'Anses fixe l'Apport Satisfaisant en fibres à 30g de fibres "
            "alimentaires par jour."
        ),
        "threshold": Decimal(30), "unit": "g/day", "notes": None,
    },
    {
        "id": "anses_saturated_fat",
        "quote": "AGS totaux : < 12% de l'AET (Niveau d'apport maximal)",
        "threshold": Decimal(12), "unit": "% energy",
        "notes": "AET is the day's total energy. The app applies it to your calorie target.",
    },
]


def upgrade() -> None:
    # What a food is, beyond its nutrients. Catalogue-side: it belongs to the product row and
    # goes with it. NULL is "not known", never "none".
    op.create_table(
        "product_info",
        sa.Column(
            "product_id", sa.Integer, sa.ForeignKey("product.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("food_group", sa.Text),
        sa.Column("category", sa.Text),
        sa.Column("stores", sa.Text),
        sa.Column("milk_sugar_lower", sa.Numeric),
        sa.Column("milk_sugar_upper", sa.Numeric),
        sa.Column("ingredients", sa.Text),
        sa.Column("allergens", ARRAY(sa.Text)),
        sa.Column("traces", ARRAY(sa.Text)),
        sa.Column("labels", ARRAY(sa.Text)),
        # When the full Open Food Facts record was read; NULL means never.
        sa.Column("checked_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_product_info_category", "product_info", ["category"])

    # Plain names people type ("yaourt", "2 eggs") with usual amounts, for typed logging.
    op.create_table(
        "everyday_food",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column(
            "product_id", sa.Integer, sa.ForeignKey("product.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("names", ARRAY(sa.Text), nullable=False),
        sa.Column("portion", sa.Numeric, nullable=False),
        sa.Column("piece", sa.Numeric),
        sa.Column("slice", sa.Numeric),
    )
    # When a dish is eaten: 'breakfast' or 'snack'; NULL is lunch or dinner.
    op.add_column("meal_template", sa.Column("moment", sa.Text))

    op.create_table(
        "food_rules",
        sa.Column("singleton", sa.Boolean, primary_key=True, server_default=sa.true()),
        sa.Column("halal", sa.Boolean, nullable=False),
        sa.Column("no_pork", sa.Boolean, nullable=False),
        sa.Column("no_alcohol", sa.Boolean, nullable=False),
        sa.Column("allergens", ARRAY(sa.Text), nullable=False),
        sa.Column("store", sa.Text),
        sa.Column("data_generation", sa.Integer, nullable=False),
        sa.CheckConstraint("singleton", name="ck_food_rules_singleton"),
        sa.CheckConstraint("data_generation >= 1", name="ck_food_rules_data_generation"),
    )

    card = sa.table(
        "guideline_card",
        *(sa.column(c, sa.Text) for c in ("id", "source_org", "title", "quote", "url")),
        sa.column("retrieved_on", sa.Date), sa.column("threshold", sa.Numeric(asdecimal=True)),
        sa.column("unit", sa.Text), sa.column("notes", sa.Text),
    )
    op.bulk_insert(card, [
        {**c, "source_org": "ANSES", "title": _TITLE, "url": _URL, "retrieved_on": _RETRIEVED}
        for c in _CARDS
    ])
    # who_free_sugars stays: past reviews cite it. No rule uses it any more.


def downgrade() -> None:
    op.execute(
        "DELETE FROM guideline_card WHERE id IN ('anses_sugars', 'anses_fibre', "
        "'anses_saturated_fat')"
    )
    op.drop_table("food_rules")
    op.drop_column("meal_template", "moment")
    op.drop_table("everyday_food")
    op.drop_table("product_info")
