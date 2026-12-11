"""Load outstanding bills and ask Uniform Cost Search for a payment plan.

The plan is a recommendation. This module does not pay bills, insert
transactions, or change stored balances.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from database.errors import ValidationError
from database.money import format_pkr
from database.services.catalog import list_bill_views
from database.services.financial_service import calculate_cash_flow_summary
from database.validation import require_minor_amount

from ai.optimization.penalty import calculate_penalty
from ai.optimization.baselines import Comparison, compare_methods
from ai.optimization.ucs import Candidate, PaymentPlan, uniform_cost_search

MAX_CANDIDATES = 8

OPTIMALITY = (
    "Uniform Cost Search expands the lowest accumulated score first. "
    "Every deferral score is zero or greater, so the first completed plan is optimal "
    "for the selected bills. The search does not rank the bills once and stop."
)


@dataclass(frozen=True)
class OptimizationResult:
    """A recommendation plus the cash figure it was checked against."""

    available_cash: int
    candidate_count: int
    excluded_count: int
    scope_note: str
    plan: PaymentPlan
    comparison: Comparison | None = None


def list_outstanding_bills(*, as_of: date, db_path: Path | None = None) -> list[dict]:
    """Return unpaid and partially paid bills. Paid bills are omitted."""
    views = list_bill_views(as_of=as_of.isoformat(), db_path=db_path)
    outstanding = [bill for bill in views if int(bill["outstanding"]) > 0]
    return sorted(outstanding, key=lambda bill: (int(bill["id"]), bill["bill_number"]))


def optimize(
    *,
    budget: int,
    bill_ids: list[int] | None = None,
    as_of: date,
    db_path: Path | None = None,
) -> OptimizationResult:
    """Search the selected outstanding bills without writing to the database.

    ``budget`` is paisa. It must be between zero and the current available cash.
    Available cash is the opening balance plus income minus expenses. Unpaid
    invoices are not added to it.

    When ``bill_ids`` is omitted, every outstanding bill is used if there are
    at most eight. More than eight outstanding bills must be chosen explicitly.
    """
    if not isinstance(as_of, date) or isinstance(as_of, bool):
        raise ValidationError("The as-of date is required.")
    available = int(calculate_cash_flow_summary(db_path=db_path)["available_balance"])
    chosen_budget = require_minor_amount(budget, allow_zero=True)
    if chosen_budget > available:
        raise ValidationError(
            f"The optimization budget cannot exceed available cash ({format_pkr(available)})."
        )

    outstanding = list_outstanding_bills(as_of=as_of, db_path=db_path)
    chosen, excluded = _select(outstanding, bill_ids)
    candidates = [_candidate(bill, as_of) for bill in chosen]
    plan = uniform_cost_search(candidates, chosen_budget)
    comparison = compare_methods(candidates, chosen_budget) if candidates else None
    return OptimizationResult(
        available_cash=available,
        candidate_count=len(chosen),
        excluded_count=excluded,
        scope_note=_scope_note(len(chosen), excluded),
        plan=plan,
        comparison=comparison,
    )


def _select(outstanding: list[dict], bill_ids: list[int] | None) -> tuple[list[dict], int]:
    by_id = {int(bill["id"]): bill for bill in outstanding}
    if bill_ids is None:
        if len(outstanding) > MAX_CANDIDATES:
            raise ValidationError(
                f"{len(outstanding)} bills are outstanding. Select at most {MAX_CANDIDATES} candidates. "
                "Bills left out are not part of the plan."
            )
        return list(outstanding), 0

    if any(isinstance(bill_id, bool) or not isinstance(bill_id, int) for bill_id in bill_ids):
        raise ValidationError("Select bills by their stored id.")
    if len(bill_ids) != len(set(bill_ids)):
        raise ValidationError("Each bill can be selected once.")
    if not bill_ids:
        raise ValidationError("Select at least one outstanding bill.")
    if len(bill_ids) > MAX_CANDIDATES:
        raise ValidationError(
            f"Select at most {MAX_CANDIDATES} bills. This plan is optimal only for the bills you include."
        )
    missing = [bill_id for bill_id in bill_ids if bill_id not in by_id]
    if missing:
        raise ValidationError("Only outstanding bills can be optimized. Paid bills are excluded.")
    chosen = [by_id[bill_id] for bill_id in bill_ids]
    return chosen, len(outstanding) - len(chosen)


def _candidate(bill: dict, as_of: date) -> Candidate:
    penalty = calculate_penalty(
        category=bill["category"],
        outstanding=int(bill["outstanding"]),
        due_date=bill["due_date"],
        as_of=as_of,
        late_fee=None,
    )
    return Candidate(
        bill_id=int(bill["id"]),
        bill_number=bill["bill_number"],
        vendor_name=bill["vendor_name"],
        category=bill["category"],
        total_amount=int(bill["total_amount"]),
        outstanding=int(bill["outstanding"]),
        issue_date=bill["issue_date"],
        due_date=bill["due_date"],
        status=bill["status"],
        penalty=penalty,
    )


def _scope_note(selected: int, excluded: int) -> str:
    if selected == 0:
        return "There are no outstanding bills to optimize."
    if excluded == 0:
        return (
            "Every outstanding bill is in this candidate set. "
            "The plan is optimal for those bills, and it does not treat unpaid invoices as cash."
        )
    noun = "bill was" if excluded == 1 else "bills were"
    return (
        f"The plan is optimal for the {selected} selected bills. "
        f"{excluded} outstanding {noun} left out, so this is not a plan for every obligation."
    )
