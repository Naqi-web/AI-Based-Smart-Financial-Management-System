"""Knowledge base for CLO 3: propositions and rules written in propositional logic.

Each proposition is a named true/false fact computed from stored records. Each
rule is a conjunction or disjunction of propositions that concludes a risk level.
The inference engine (``engine.py``) fires every rule whose condition is true and
keeps the highest level. When no HIGH or MEDIUM rule fires the level is LOW.

The thresholds are plain constants so the team can document and change them.
"""

from dataclasses import dataclass
from typing import Callable

HIGH = "High"
MEDIUM = "Medium"
LOW = "Low"
LEVEL_ORDER = {LOW: 0, MEDIUM: 1, HIGH: 2}

# Thresholds. Amounts are paisa (PKR x 100).
LARGE_BALANCE = 10_000 * 100  # PKR 10,000, from the proposal's example rule
LONG_OVERDUE_DAYS = 15  # from the proposal's example rule
SEVERE_OVERDUE_DAYS = 60
REPEAT_LATE_COUNT = 2
BILL_WINDOW_DAYS = 7


@dataclass(frozen=True)
class Proposition:
    symbol: str
    meaning: str


@dataclass(frozen=True)
class Rule:
    """IF ``expression`` THEN level. ``test`` evaluates the expression on the facts."""

    rule_id: str
    expression: str
    level: str
    explanation: str
    test: Callable[[dict[str, bool]], bool]


# ---------------------------------------------------------------- customer invoices

INVOICE_PROPOSITIONS = (
    Proposition("A", "Customer's total outstanding balance is greater than PKR 10,000"),
    Proposition("B", "Invoice is overdue by more than 15 days"),
    Proposition("C", "Invoice is past its due date"),
    Proposition("D", "Customer paid at least 2 earlier invoices late"),
    Proposition("E", "Invoice is overdue by more than 60 days"),
)

INVOICE_RULES = (
    Rule("R1", "A ∧ B", HIGH, "A large balance has been overdue for more than 15 days.",
         lambda f: f["A"] and f["B"]),
    Rule("R2", "E", HIGH, "The invoice has been overdue for more than 60 days.",
         lambda f: f["E"]),
    Rule("R3", "B ∧ D", HIGH, "A repeat late payer is more than 15 days overdue.",
         lambda f: f["B"] and f["D"]),
    Rule("R4", "A ∧ C", MEDIUM, "A large balance is past its due date.",
         lambda f: f["A"] and f["C"]),
    Rule("R5", "B", MEDIUM, "The invoice is more than 15 days overdue.",
         lambda f: f["B"]),
    Rule("R6", "C ∧ D", MEDIUM, "A repeat late payer is past the due date.",
         lambda f: f["C"] and f["D"]),
    Rule("R7", "A ∧ D", MEDIUM, "A repeat late payer owes a large balance.",
         lambda f: f["A"] and f["D"]),
)


def invoice_facts(*, customer_outstanding: int, days_overdue: int, earlier_late: int) -> dict[str, bool]:
    """Ground the invoice propositions for one open invoice."""
    return {
        "A": customer_outstanding > LARGE_BALANCE,
        "B": days_overdue > LONG_OVERDUE_DAYS,
        "C": days_overdue > 0,
        "D": earlier_late >= REPEAT_LATE_COUNT,
        "E": days_overdue > SEVERE_OVERDUE_DAYS,
    }


# ---------------------------------------------------------------- business cash position

CASH_PROPOSITIONS = (
    Proposition("F", "At least one bill is overdue"),
    Proposition("G", "All outstanding bills together exceed available cash"),
    Proposition("H", "Bills due in the next 7 days (or overdue) exceed available cash"),
    Proposition("I", "Available cash is below the minimum cash setting"),
    Proposition("J", "More than half of customer receivables are overdue"),
)

CASH_RULES = (
    Rule("C1", "H", HIGH, "Cash cannot cover the bills that are overdue or due within 7 days.",
         lambda f: f["H"]),
    Rule("C2", "F ∧ G", HIGH, "Bills are already overdue and cash cannot cover all open bills.",
         lambda f: f["F"] and f["G"]),
    Rule("C3", "I ∧ J", HIGH, "Cash is below the minimum and most receivables are overdue.",
         lambda f: f["I"] and f["J"]),
    Rule("C4", "G", MEDIUM, "Open bills exceed available cash.", lambda f: f["G"]),
    Rule("C5", "F", MEDIUM, "At least one bill is overdue.", lambda f: f["F"]),
    Rule("C6", "I", MEDIUM, "Available cash is below the minimum you set.", lambda f: f["I"]),
    Rule("C7", "J", MEDIUM, "More than half of what customers owe is overdue.", lambda f: f["J"]),
)


def cash_facts(
    *,
    available: int,
    minimum_cash: int | None,
    bills_outstanding: int,
    near_bills_outstanding: int,
    overdue_bill_count: int,
    receivables: int,
    overdue_receivables: int,
) -> dict[str, bool]:
    """Ground the cash propositions for the business."""
    return {
        "F": overdue_bill_count > 0,
        "G": bills_outstanding > available,
        "H": near_bills_outstanding > available,
        "I": minimum_cash is not None and available < minimum_cash,
        "J": receivables > 0 and overdue_receivables * 2 > receivables,
    }


def infer(rules: tuple[Rule, ...], facts: dict[str, bool]) -> tuple[str, list[Rule]]:
    """Fire every rule whose condition holds. Return the highest level and the fired rules."""
    fired = [rule for rule in rules if rule.test(facts)]
    level = LOW
    for rule in fired:
        if LEVEL_ORDER[rule.level] > LEVEL_ORDER[level]:
            level = rule.level
    return level, fired
