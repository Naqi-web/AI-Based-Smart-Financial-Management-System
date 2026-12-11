"""Uniform Cost Search bill optimizer. Records in this file are fictional."""

from datetime import date
from pathlib import Path

import pytest

from database.connection import connect
from database.errors import ValidationError
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice
from database.services.financial_service import record_bill_payment
from ai.optimization.bill_optimizer import optimize
from ai.optimization.penalty import CATEGORY_WEIGHT, calculate_penalty
from ai.optimization.ucs import (
    DEFER,
    PAY,
    Candidate,
    Penalty,
    goal_test,
    initial_state,
    path_cost,
    successors,
    uniform_cost_search,
)

AS_OF = date(2026, 12, 10)


def _penalty(score: int) -> Penalty:
    return Penalty(
        score=score,
        category_weight=score,
        time_score=0,
        amount_score=0,
        fee_score=0,
        days_overdue=0,
        days_until=0,
        late_fee=None,
        label="Estimated urgency score",
    )


def _candidate(bill_id: int, outstanding: int, score: int, *, number: str | None = None) -> Candidate:
    return Candidate(
        bill_id=bill_id,
        bill_number=number or f"BILL-{bill_id}",
        vendor_name="Northwind Supplies",
        category="other",
        total_amount=outstanding,
        outstanding=outstanding,
        issue_date="2026-12-01",
        due_date="2026-12-20",
        status="Pending",
        penalty=_penalty(score),
    )


def _actions(plan) -> list[tuple[str, int]]:
    return [(item.action, item.candidate.bill_id) for item in plan.decisions]


def test_successors_offer_pay_only_when_the_budget_covers_the_balance() -> None:
    bill = _candidate(1, 60, 10)
    both = successors(bill, 0, 100)
    assert [item.action for item in both] == [PAY, DEFER]
    assert both[0].added_cost == 0
    assert both[0].remaining_budget == 40
    assert both[1].added_cost == 10
    assert both[1].remaining_budget == 100
    assert [item.action for item in successors(bill, 0, 59)] == [DEFER]


def test_goal_initial_state_and_path_cost() -> None:
    assert initial_state(500) == (0, 500)
    assert goal_test(3, 3)
    assert not goal_test(2, 3)
    assert path_cost([10, 0, 25]) == 35
    with pytest.raises(ValidationError):
        path_cost([-1])


def test_ucs_rejects_the_greedy_single_highest_score() -> None:
    bills = [
        _candidate(1, 100, 50, number="LARGE"),
        _candidate(2, 60, 40, number="S1"),
        _candidate(3, 40, 40, number="S2"),
    ]
    plan = uniform_cost_search(bills, 100)
    assert _actions(plan) == [(DEFER, 1), (PAY, 2), (PAY, 3)]
    assert plan.total_penalty == 50
    assert plan.spent == 100
    assert plan.remaining == 0


def test_equal_cost_plans_pay_the_earlier_bill() -> None:
    bills = [_candidate(1, 50, 30), _candidate(2, 50, 30)]
    plan = uniform_cost_search(bills, 50)
    assert _actions(plan) == [(PAY, 1), (DEFER, 2)]
    assert plan.total_penalty == 30


def test_search_is_deterministic_and_does_not_expand_a_state_twice() -> None:
    # Paying bill 1 or bill 2 reaches (index 2, budget 0) at the same cost.
    # The second copy is discarded by the best-cost map and is not expanded.
    bills = [_candidate(1, 30, 100), _candidate(2, 30, 100), _candidate(3, 30, 1)]
    first = uniform_cost_search(bills, 30)
    second = uniform_cost_search(bills, 30)
    assert _actions(first) == _actions(second) == [(PAY, 1), (DEFER, 2), (DEFER, 3)]
    assert first.total_penalty == 101
    assert first.stats.pruned >= 1
    assert first.stats.explored < first.stats.generated
    assert first.stats.explored <= 15


def test_empty_set_zero_budget_all_affordable_and_none_affordable() -> None:
    empty = uniform_cost_search([], 400)
    assert empty.decisions == ()
    assert empty.total_penalty == 0
    assert empty.remaining == 400
    assert empty.stats.explored == 1

    blocked = uniform_cost_search([_candidate(1, 80, 12), _candidate(2, 40, 9)], 0)
    assert [item.action for item in blocked.decisions] == [DEFER, DEFER]
    assert blocked.spent == 0
    assert blocked.total_penalty == 21

    affordable = uniform_cost_search([_candidate(1, 20, 8), _candidate(2, 30, 9)], 100)
    assert [item.action for item in affordable.decisions] == [PAY, PAY]
    assert affordable.total_penalty == 0
    assert affordable.remaining == 50

    too_small = uniform_cost_search([_candidate(1, 90, 8), _candidate(2, 80, 7)], 70)
    assert [item.action for item in too_small.decisions] == [DEFER, DEFER]


def test_penalty_formula_examples_and_ordering() -> None:
    salaries = calculate_penalty(category="salaries", outstanding=2_000_000, due_date="2026-12-05", as_of=AS_OF)
    electricity = calculate_penalty(category="electricity", outstanding=800_000, due_date="2026-12-13", as_of=AS_OF)
    rent_today = calculate_penalty(category="warehouse_rent", outstanding=1_500_000, due_date="2026-12-10", as_of=AS_OF)
    other_later = calculate_penalty(category="other", outstanding=100_000, due_date="2027-03-10", as_of=AS_OF)
    assert salaries.score == 2_125
    assert salaries.days_overdue == 5
    assert electricity.score == 1_150
    assert electricity.days_until == 3
    assert rent_today.score == 1_450
    assert rent_today.days_overdue == 0
    assert other_later.score == 60
    assert other_later.time_score == 0
    assert salaries.label == "Estimated urgency score"
    assert "not a monetary fine" in salaries.summary()
    assert "No late fee is stored" in electricity.summary()

    overdue_other = calculate_penalty(category="other", outstanding=100_000, due_date="2026-12-09", as_of=AS_OF)
    distant_salaries = calculate_penalty(category="salaries", outstanding=100_000, due_date="2027-01-19", as_of=AS_OF)
    soon_salaries = calculate_penalty(category="salaries", outstanding=100_000, due_date="2026-12-11", as_of=AS_OF)
    assert overdue_other.days_overdue == 1
    assert overdue_other.score > distant_salaries.score
    assert soon_salaries.score > overdue_other.score

    same_day = "2026-12-20"
    scores = [
        calculate_penalty(category=category, outstanding=100_000, due_date=same_day, as_of=AS_OF).score
        for category in ("salaries", "warehouse_rent", "electricity", "gas", "water", "maintenance", "other")
    ]
    assert scores == sorted(scores, reverse=True)
    assert scores == [CATEGORY_WEIGHT[name] + 500 + 10 for name in (
        "salaries", "warehouse_rent", "electricity", "gas", "water", "maintenance", "other"
    )]


def test_recorded_late_fee_is_optional_and_negative_scores_are_rejected() -> None:
    plain = calculate_penalty(category="gas", outstanding=100_000, due_date="2026-12-20", as_of=AS_OF)
    recorded = calculate_penalty(
        category="gas", outstanding=100_000, due_date="2026-12-20", as_of=AS_OF, late_fee=50_000
    )
    assert plain.late_fee is None
    assert plain.fee_score == 0
    assert recorded.fee_score == 500
    assert recorded.score == plain.score + 500
    assert "recorded late fee" in recorded.summary()
    with pytest.raises(ValidationError):
        calculate_penalty(category="gas", outstanding=-1, due_date="2026-12-20", as_of=AS_OF)


def _open(db_path: Path, cash: str = "500.00") -> None:
    create_profile(business_name="Northwind Studio", opening_balance=to_minor_units(cash), db_path=db_path)


def _bill(db_path: Path, number: str, category: str, amount: str, due: str, *, issue: str = "2026-12-01") -> dict:
    return create_bill(
        bill_number=number,
        vendor_name="City Supplies",
        category=category,
        total_amount=to_minor_units(amount),
        issue_date=issue,
        due_date=due,
        db_path=db_path,
    )


def _rows(db_path: Path) -> dict[str, list[tuple]]:
    with connect(db_path) as connection:
        stored = {}
        for name in ("bills", "bill_payments", "financial_transactions", "customer_invoices", "customers"):
            found = connection.execute(f"SELECT * FROM {name} ORDER BY id").fetchall()
            stored[name] = [tuple(row) for row in found]
        return stored


def test_database_plan_pays_the_combination_with_the_lower_score(ready_db: Path) -> None:
    _open(ready_db, "500.00")
    large = _bill(ready_db, "LARGE", "other", "100.00", "2026-11-01", issue="2026-10-01")
    first = _bill(ready_db, "S1", "salaries", "60.00", "2026-12-11")
    second = _bill(ready_db, "S2", "warehouse_rent", "40.00", "2026-12-12")
    before = _rows(ready_db)
    result = optimize(budget=to_minor_units("100.00"), as_of=AS_OF, db_path=ready_db)
    assert _rows(ready_db) == before
    assert {item.candidate.bill_number for item in result.plan.pay} == {"S1", "S2"}
    assert {item.candidate.bill_id for item in result.plan.defer} == {large["id"]}
    assert result.plan.total_penalty == calculate_penalty(
        category="other", outstanding=to_minor_units("100.00"), due_date="2026-11-01", as_of=AS_OF
    ).score
    assert result.plan.spent == to_minor_units("100.00")
    assert result.excluded_count == 0
    assert result.candidate_count == 3
    assert all(item.candidate.penalty.late_fee is None for item in result.plan.decisions)
    assert "Every outstanding bill" in result.scope_note
    assert first["id"] != second["id"]


def test_partial_bill_uses_the_remaining_balance_and_paid_bills_are_skipped(ready_db: Path) -> None:
    _open(ready_db, "500.00")
    partial = _bill(ready_db, "PART", "electricity", "200.00", "2026-12-18")
    paid = _bill(ready_db, "PAID", "water", "30.00", "2026-12-18")
    record_bill_payment(bill_id=partial["id"], amount=to_minor_units("100.00"), payment_date="2026-12-08", db_path=ready_db)
    record_bill_payment(bill_id=paid["id"], amount=to_minor_units("30.00"), payment_date="2026-12-08", db_path=ready_db)
    before = _rows(ready_db)
    result = optimize(budget=to_minor_units("100.00"), as_of=AS_OF, db_path=ready_db)
    assert _rows(ready_db) == before
    assert [item.candidate.bill_number for item in result.plan.decisions] == ["PART"]
    assert result.plan.pay[0].candidate.outstanding == to_minor_units("100.00")
    assert result.plan.pay[0].candidate.total_amount == to_minor_units("200.00")
    assert result.plan.pay[0].candidate.penalty.amount_score == 1
    assert result.plan.pay[0].action == PAY


def test_budget_cannot_exceed_cash_and_invoices_are_not_cash(ready_db: Path) -> None:
    _open(ready_db, "50.00")
    _bill(ready_db, "RENT", "warehouse_rent", "40.00", "2026-12-12")
    customer = add_customer(name="Ayesha Khan", db_path=ready_db)
    create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-1",
        total_amount=to_minor_units("200.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    before = _rows(ready_db)
    with pytest.raises(ValidationError, match="available cash"):
        optimize(budget=to_minor_units("50.01"), as_of=AS_OF, db_path=ready_db)
    with pytest.raises(ValidationError):
        optimize(budget=-1, as_of=AS_OF, db_path=ready_db)
    kept = optimize(budget=to_minor_units("20.00"), as_of=AS_OF, db_path=ready_db)
    assert kept.available_cash == to_minor_units("50.00")
    assert kept.plan.budget == to_minor_units("20.00")
    assert _rows(ready_db) == before


def test_no_outstanding_bills_returns_an_empty_plan(ready_db: Path) -> None:
    _open(ready_db, "25.00")
    result = optimize(budget=to_minor_units("25.00"), as_of=AS_OF, db_path=ready_db)
    assert result.candidate_count == 0
    assert result.plan.decisions == ()
    assert result.plan.total_penalty == 0


def test_candidate_selection_is_required_past_eight_bills(ready_db: Path) -> None:
    _open(ready_db, "1000.00")
    created = [
        _bill(ready_db, f"BILL-{index}", "maintenance", "10.00", "2026-12-28")
        for index in range(1, 10)
    ]
    with pytest.raises(ValidationError, match="Select at most 8"):
        optimize(budget=to_minor_units("30.00"), as_of=AS_OF, db_path=ready_db)
    chosen = [bill["id"] for bill in created[:8]]
    before = _rows(ready_db)
    result = optimize(budget=to_minor_units("30.00"), bill_ids=chosen, as_of=AS_OF, db_path=ready_db)
    assert _rows(ready_db) == before
    assert result.candidate_count == 8
    assert result.excluded_count == 1
    assert created[8]["id"] not in {item.candidate.bill_id for item in result.plan.decisions}
    assert "left out" in result.scope_note
    with pytest.raises(ValidationError, match="at most 8"):
        optimize(
            budget=to_minor_units("30.00"),
            bill_ids=[bill["id"] for bill in created],
            as_of=AS_OF,
            db_path=ready_db,
        )


def test_selecting_a_subset_limits_the_claim_of_optimality(ready_db: Path) -> None:
    _open(ready_db, "200.00")
    first = _bill(ready_db, "KEEP-1", "gas", "15.00", "2026-12-15")
    second = _bill(ready_db, "KEEP-2", "water", "15.00", "2026-12-16")
    _bill(ready_db, "LEAVE", "other", "15.00", "2026-12-17")
    result = optimize(
        budget=to_minor_units("15.00"),
        bill_ids=[first["id"], second["id"]],
        as_of=AS_OF,
        db_path=ready_db,
    )
    assert {item.candidate.bill_number for item in result.plan.decisions} == {"KEEP-1", "KEEP-2"}
    assert result.excluded_count == 1
    assert "not a plan for every obligation" in result.scope_note


def test_zero_budget_defers_every_selected_bill(ready_db: Path) -> None:
    _open(ready_db, "80.00")
    _bill(ready_db, "ONE", "gas", "20.00", "2026-12-19")
    _bill(ready_db, "TWO", "water", "20.00", "2026-12-21")
    result = optimize(budget=0, as_of=AS_OF, db_path=ready_db)
    assert result.plan.spent == 0
    assert result.plan.remaining == 0
    assert [item.action for item in result.plan.decisions] == [DEFER, DEFER]
    assert "above the optimization budget" in result.plan.decisions[0].reason
