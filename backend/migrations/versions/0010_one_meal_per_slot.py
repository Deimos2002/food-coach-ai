"""One meal per day and type, and no log that contradicts itself.

- Two screens could each create a breakfast: both counted, only one could be edited. Their foods
  are put together under the oldest one; no food and no amount changes.
- A meal with food in it is not a skipped meal.
- A day marked complete without any food is an unknown day, not a day of zero.

Revision ID: 0010_one_meal_per_slot
Revises: 0009_france_first
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0010_one_meal_per_slot"
down_revision: str | None = "0009_france_first"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("LOCK TABLE meal, meal_item, day IN SHARE ROW EXCLUSIVE MODE")
    op.execute(
        """
        UPDATE meal_item i SET meal_id = k.id
        FROM meal m JOIN (SELECT day, meal_type, min(id) AS id FROM meal GROUP BY day, meal_type) k
             ON k.day = m.day AND k.meal_type = m.meal_type
        WHERE i.meal_id = m.id AND m.id <> k.id
        """
    )
    op.execute(
        "DELETE FROM meal m USING meal k WHERE k.day = m.day AND k.meal_type = m.meal_type AND k.id < m.id"
    )
    op.execute(
        "UPDATE meal m SET skipped = false WHERE skipped "
        "AND EXISTS (SELECT 1 FROM meal_item i WHERE i.meal_id = m.id)"
    )
    op.execute(
        "UPDATE day d SET status = 'not_logged', completed_at = NULL WHERE status = 'complete' "
        "AND NOT EXISTS (SELECT 1 FROM meal m JOIN meal_item i ON i.meal_id = m.id WHERE m.day = d.day)"
    )
    op.create_index("uq_meal_day_type", "meal", ["day", "meal_type"], unique=True)
    op.drop_index("ix_meal_day", "meal")  # the new index starts with the day too


def downgrade() -> None:
    op.create_index("ix_meal_day", "meal", ["day"])
    op.drop_index("uq_meal_day_type", "meal")
