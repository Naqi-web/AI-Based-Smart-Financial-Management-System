"""Estimated urgency score for deferring a bill.

Bills do not store a late-payment fee. The number this module returns is an
estimated urgency score, not a monetary fine and not an invented late fee.

Formula
-------

::

    score = category_weight + time_score + amount_score + fee_score

Category weights, highest first:

    salaries         800
    warehouse_rent   700
    electricity      500
    gas              400
    water            350
    maintenance      150
    other             50

Time score, using the same overdue rule as the rest of the application
(a bill due on the as-of date is not overdue):

    if days_overdue > 0:
        time_score = 1000 + 25 * days_overdue
    else:
        time_score = max(0, 600 - 10 * days_until_due)

Amount score uses the outstanding balance, not the original total:

    amount_score = outstanding_paisa // 10000

That is one point for every PKR 100 still unpaid. A partial payment therefore
lowers the score.

Fee score is 0 unless a caller supplies a recorded late fee. The database has
no late-fee column, and the optimizer does not invent one. A supplied fee adds
one point per rupee (``late_fee_paisa // 100``) and the label says that a
recorded fee was included. The total is still a score, not a fine.

The score is always an integer and is never negative.

Examples, as of 10 Dec 2026
----------------------------

Salaries, due 5 Dec 2026, outstanding PKR 20,000.
Overdue 5 days. 800 + (1000 + 125) + 200 = 2,125.

Electricity, due 13 Dec 2026, outstanding PKR 8,000.
Due in 3 days. 500 + (600 - 30) + 80 = 1,150.

Warehouse rent, due 10 Dec 2026, outstanding PKR 15,000.
Due today, so not overdue. 700 + 600 + 150 = 1,450.

Other, due 10 Mar 2027, outstanding PKR 1,000.
Due in 90 days, so the time score is 0. 50 + 0 + 10 = 60.

An "other" bill overdue by 1 day (1,085 at PKR 1,000 outstanding) outranks
salaries due in 40 days (1,010). Salaries due tomorrow (1,400) still outrank
that one-day overdue "other" bill, because the category weight remains part
of the score.
"""

from dataclasses import dataclass
from datetime import date

from database.constants import BILL_CATEGORIES
from database.errors import ValidationError
from database.money import format_pkr
from database.validation import require_date, require_minor_amount

CATEGORY_WEIGHT = {
    "salaries": 800,
    "warehouse_rent": 700,
    "electricity": 500,
    "gas": 400,
    "water": 350,
    "maintenance": 150,
    "other": 50,
}
OVERDUE_BASE = 1000
OVERDUE_PER_DAY = 25
DUE_SOON_BASE = 600
DUE_SOON_PER_DAY = 10
AMOUNT_UNIT_PAISA = 10_000

ESTIMATED_LABEL = "Estimated urgency score"


@dataclass(frozen=True)
class Penalty:
    """One bill's non-negative urgency score and the parts that produced it."""

    score: int
    category_weight: int
    time_score: int
    amount_score: int
    fee_score: int
    days_overdue: int
    days_until: int
    late_fee: int | None
    label: str

    def summary(self) -> str:
        """Explain the score in one sentence the plan can show beside the bill."""
        if self.days_overdue > 0:
            unit = "day" if self.days_overdue == 1 else "days"
            when = f"Overdue by {self.days_overdue} {unit}"
        elif self.days_until == 0:
            when = "Due today"
        else:
            unit = "day" if self.days_until == 1 else "days"
            when = f"Due in {self.days_until} {unit}"
        if self.late_fee is None:
            fee = (
                "No late fee is stored on the bill, so this number is an "
                "estimated urgency score, not a monetary fine."
            )
        else:
            fee = (
                f"A recorded late fee of {format_pkr(self.late_fee)} adds {self.fee_score:,} "
                "to the score. The total is still an urgency score, not a fine."
            )
        return (
            f"{when}. Category weight {self.category_weight:,}. "
            f"Timing score {self.time_score:,}. Amount score {self.amount_score:,}. {fee}"
        )


def calculate_penalty(
    *,
    category: str,
    outstanding: int,
    due_date: str,
    as_of: date,
    late_fee: int | None = None,
) -> Penalty:
    """Return the deferral score for one outstanding bill."""
    if category not in CATEGORY_WEIGHT or category not in BILL_CATEGORIES:
        allowed = ", ".join(BILL_CATEGORIES)
        raise ValidationError(f"Category must be one of: {allowed}.")
    outstanding = require_minor_amount(outstanding, allow_zero=True)
    due = date.fromisoformat(require_date(due_date, "Due date"))
    if not isinstance(as_of, date) or isinstance(as_of, bool):
        raise ValidationError("The as-of date is required.")
    fee_score, stored_fee = _fee_score(late_fee)
    days_overdue = max(0, (as_of - due).days)
    days_until = max(0, (due - as_of).days)
    if days_overdue > 0:
        time_score = OVERDUE_BASE + OVERDUE_PER_DAY * days_overdue
    else:
        time_score = max(0, DUE_SOON_BASE - DUE_SOON_PER_DAY * days_until)
    amount_score = outstanding // AMOUNT_UNIT_PAISA
    category_weight = CATEGORY_WEIGHT[category]
    score = category_weight + time_score + amount_score + fee_score
    if score < 0:
        raise ValidationError("The urgency score cannot be negative.")
    return Penalty(
        score=score,
        category_weight=category_weight,
        time_score=time_score,
        amount_score=amount_score,
        fee_score=fee_score,
        days_overdue=days_overdue,
        days_until=days_until,
        late_fee=stored_fee,
        label=ESTIMATED_LABEL,
    )


def _fee_score(late_fee: int | None) -> tuple[int, int | None]:
    if late_fee is None:
        return 0, None
    amount = require_minor_amount(late_fee, allow_zero=True)
    return amount // 100, amount
