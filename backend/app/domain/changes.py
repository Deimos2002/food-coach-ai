"""Has a daily figure moved between two groups of days? (docs/design/plate-look.md)

What someone eats swings a lot from one day to the next, so two averages always differ a little.
A change is named only when the gap is 2.5 times its standard error: with four figures on the
page, a chance difference then passes for a change about once in twenty times. It must also be
worth telling, a tenth of what it was.

Pure: Decimal only, no I/O.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

MIN_DAYS = 6
CERTAIN = Decimal("2.5")
WORTH_TELLING = Decimal("0.1")


def _mean_and_error(values: Sequence[Decimal]) -> tuple[Decimal, Decimal]:
    """The average, and its squared standard error."""
    n = len(values)
    mean = sum(values, Decimal(0)) / n
    return mean, sum(((v - mean) ** 2 for v in values), Decimal(0)) / (n - 1) / n


def change(before: Sequence[Decimal], after: Sequence[Decimal]) -> str | None:
    """ "up", "down" or "unclear"; None with too few days to tell."""
    if min(len(before), len(after)) < MIN_DAYS:
        return None
    (first, first_error), (last, last_error) = _mean_and_error(before), _mean_and_error(after)
    gap = last - first
    least = max(CERTAIN * (first_error + last_error).sqrt(), WORTH_TELLING * first)
    if abs(gap) <= least:
        return "unclear"
    return "up" if gap > 0 else "down"
