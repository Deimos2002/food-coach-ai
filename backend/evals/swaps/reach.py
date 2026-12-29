"""How many sugary or salty products have a better one to swap to?

Takes 600 random products per nutrient from the catalogue in DATABASE_URL and counts those with a
swap: the old way (same brand, same name), any brand, and sold at the given shop. Personal food
rules are not applied: this measures the idea, not one person's settings. Writes nothing.

Usage: python -m evals.swaps.reach [shop]
"""

from __future__ import annotations

import random
import sys
import time
from decimal import Decimal

import sqlalchemy as sa

from app.config import get_settings
from app.db.engine import make_engine
from app.domain.swaps import find_swaps
from app.domain.values import Nutrient
from app.services import swaps

SAMPLE = 600
HIGH = {Nutrient.SUGARS: Decimal(10), Nutrient.SALT: Decimal("1.2")}  # per 100 g or ml
PRODUCTS = sa.text(
    "SELECT p.id FROM product p"
    " JOIN active_release a ON true"
    " JOIN product_state ps ON ps.product_id = p.id AND ps.release_id = a.release_id"
    " JOIN nutrient_value v ON v.revision_id = ps.active_revision_id AND v.nutrient = :n"
    " JOIN product_info i ON i.product_id = p.id"
    " WHERE p.barcode IS NOT NULL AND ps.status = 'active' AND v.known AND v.lower >= :low"
    " ORDER BY p.id"
)


def main(shop: str = "leclerc") -> None:
    with make_engine(get_settings().database_url).connect() as conn:
        for nutrient, low in HIGH.items():
            ids = [r[0] for r in conn.execute(PRODUCTS, {"n": nutrient.value, "low": low})]
            random.Random(7).shuffle(ids)
            finder = swaps.SwapFinder(conn)
            finder._store = shop
            finder._allowed = lambda ranked: ranked
            same_brand = any_brand = at_shop = 0
            took = []
            for pid in ids[:SAMPLE]:
                start = time.perf_counter()
                _, found = finder._find(pid, nutrient)
                took.append(time.perf_counter() - start)
                any_brand += bool(found)
                at_shop += any(c.at_store for c in found)
                row = conn.execute(
                    swaps._TARGET_SQL, {"n": nutrient.value, "pid": pid}).mappings().one()
                variants = conn.execute(swaps._VARIANTS_SQL, {
                    "n": nutrient.value, "pid": pid, "bu": row["basis_unit"],
                    "has_brand": row["brand"] is not None,
                    "toks": swaps.normalize_name(row["name"]).split(),
                }).mappings()
                same_brand += bool(find_swaps(
                    swaps._candidate(row), [swaps._candidate(v) for v in variants]))
            n = len(took)
            print(f"{nutrient.value}: {len(ids)} products, {n} tried. Same brand and name "
                  f"{same_brand / n:.1%}, any brand {any_brand / n:.1%}, at {shop} "
                  f"{at_shop / n:.1%}. Median {sorted(took)[n // 2] * 1000:.0f} ms")


if __name__ == "__main__":
    main(*sys.argv[1:2])
