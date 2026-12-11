"""Period analytics, outstanding balances, and CSV exports."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from database.errors import ValidationError
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice
from database.services.analytics import build_view, report_csv, resolve_period
from database.services.financial_service import (
    add_manual_expense,
    add_manual_income,
    calculate_total_income,
    record_bill_payment,
    record_customer_payment,
)


def _pkr(amount: str) -> int:
    return to_minor_units(amount)


def test_empty_database_has_zero_balances(ready_db: Path) -> None:
    view = build_view(db_path=ready_db)
    assert view["current"]["available_balance"] == 0
    assert view["current"]["net_cash_flow"] == 0
    assert view["current"]["customer_outstanding"] == 0
    assert view["current"]["bills_outstanding"] == 0
    assert view["period_totals"] == {"income": 0, "expenses": 0, "net_cash_flow": 0}
    assert view["monthly"] == []
    assert view["income_transactions"] == []
    assert view["invoices"] == []
    assert view["bills"] == []
    exported = report_csv("cash", view)
    assert "Available cash (current),0.00" in exported
    assert "Income in period,0.00" in exported


def test_partial_payments_move_cash_once_and_leave_the_balance(ready_db: Path) -> None:
    create_profile(business_name="Northwind Studio", opening_balance=_pkr("100000.00"), db_path=ready_db)
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-15",
        total_amount=_pkr("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    bill = create_bill(
        bill_number="BILL-ELEC",
        vendor_name="City Power",
        category="electricity",
        total_amount=_pkr("8000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-18",
        db_path=ready_db,
    )
    before = build_view(db_path=ready_db)
    assert before["current"]["available_balance"] == _pkr("100000.00")
    assert before["period_totals"]["income"] == 0
    assert before["current"]["customer_outstanding"] == _pkr("15000.00")
    assert before["current"]["bills_outstanding"] == _pkr("8000.00")

    record_customer_payment(
        invoice_id=invoice["id"],
        amount=_pkr("5000.00"),
        payment_date="2026-12-07",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=bill["id"],
        amount=_pkr("2000.00"),
        payment_date="2026-12-09",
        db_path=ready_db,
    )
    after = build_view(period="all", db_path=ready_db)
    assert after["period_totals"]["income"] == _pkr("5000.00")
    assert after["period_totals"]["income"] == calculate_total_income(db_path=ready_db)
    assert after["period_totals"]["expenses"] == _pkr("2000.00")
    assert after["period_totals"]["net_cash_flow"] == _pkr("3000.00")
    assert after["current"]["available_balance"] == _pkr("103000.00")
    assert after["current"]["net_cash_flow"] == _pkr("3000.00")
    assert after["current"]["customer_outstanding"] == _pkr("10000.00")
    assert after["current"]["bills_outstanding"] == _pkr("6000.00")
    assert after["invoice_outstanding"] == _pkr("10000.00")
    assert after["unpaid_bill_outstanding"] == _pkr("6000.00")
    assert after["paid_bills"] == []
    assert len(after["income_transactions"]) == 1
    assert after["expense_by_category"] == [{"category": "electricity", "amount": _pkr("2000.00")}]
    assert after["monthly"] == [
        {
            "month": "2026-12",
            "income": _pkr("5000.00"),
            "expenses": _pkr("2000.00"),
            "net": _pkr("3000.00"),
        }
    ]


def test_date_filters_include_both_ends_and_leave_current_cash(ready_db: Path) -> None:
    create_profile(business_name="Northwind Studio", opening_balance=_pkr("10000.00"), db_path=ready_db)
    add_manual_income(
        category="sales",
        amount=_pkr("4000.00"),
        transaction_date="2026-11-01",
        description="November opening sale",
        db_path=ready_db,
    )
    add_manual_income(
        category="sales",
        amount=_pkr("1500.00"),
        transaction_date="2026-11-30",
        description="November closing sale",
        db_path=ready_db,
    )
    add_manual_expense(
        category="transportation",
        amount=_pkr("200.00"),
        transaction_date="2026-12-07",
        description="December delivery",
        db_path=ready_db,
    )
    add_manual_income(
        category="services",
        amount=_pkr("900.00"),
        transaction_date="2026-12-13",
        description="Week ending service",
        db_path=ready_db,
    )
    today = date(2026, 12, 7)
    assert resolve_period("this_week", today=today) == (date(2026, 12, 7), date(2026, 12, 13))
    assert resolve_period("last_month", today=today) == (date(2026, 11, 1), date(2026, 11, 30))
    assert resolve_period("this_month", today=today) == (date(2026, 12, 1), date(2026, 12, 31))
    assert resolve_period("this_year", today=today) == (date(2026, 1, 1), date(2026, 12, 31))

    last_month = build_view(period="last_month", today=today, db_path=ready_db)
    assert last_month["period_totals"]["income"] == _pkr("5500.00")
    assert last_month["period_totals"]["expenses"] == 0
    assert last_month["current"]["available_balance"] == _pkr("16200.00")
    assert last_month["current"]["customer_outstanding"] == 0

    this_week = build_view(period="this_week", today=today, db_path=ready_db)
    assert this_week["period_totals"]["income"] == _pkr("900.00")
    assert this_week["period_totals"]["expenses"] == _pkr("200.00")
    assert this_week["period_totals"]["net_cash_flow"] == _pkr("700.00")
    assert this_week["current"]["available_balance"] == last_month["current"]["available_balance"]

    edges = build_view(period="custom", start="2026-11-01", end="2026-11-30", db_path=ready_db)
    assert edges["period_totals"]["income"] == _pkr("5500.00")
    missed = build_view(period="custom", start="2026-11-02", end="2026-11-29", db_path=ready_db)
    assert missed["period_totals"]["income"] == 0
    with pytest.raises(ValidationError):
        build_view(period="custom", start="2026-12-10", end="2026-12-01", db_path=ready_db)


def test_historical_months_and_filtered_outstanding(ready_db: Path) -> None:
    customer = add_customer(name="Owen Blake", db_path=ready_db)
    create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-NOV",
        total_amount=_pkr("3000.00"),
        issue_date="2026-11-12",
        due_date="2026-11-20",
        db_path=ready_db,
    )
    create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-DEC",
        total_amount=_pkr("7000.00"),
        issue_date="2026-12-02",
        due_date="2026-12-28",
        db_path=ready_db,
    )
    create_bill(
        bill_number="BILL-OLD",
        vendor_name="Harbor Property",
        category="warehouse_rent",
        total_amount=_pkr("2000.00"),
        issue_date="2026-11-05",
        due_date="2026-11-18",
        db_path=ready_db,
    )
    december = build_view(period="custom", start="2026-12-01", end="2026-12-31", today=date(2026, 12, 7), db_path=ready_db)
    assert december["current"]["customer_outstanding"] == _pkr("10000.00")
    assert december["invoice_outstanding"] == _pkr("7000.00")
    assert [row["invoice_number"] for row in december["invoices"]] == ["INV-DEC"]
    assert december["current"]["bills_outstanding"] == _pkr("2000.00")
    assert december["bills"] == []
    assert december["monthly"] == []

    november = build_view(period="custom", start="2026-11-01", end="2026-11-30", today=date(2026, 12, 7), db_path=ready_db)
    assert november["overdue_bill_outstanding"] == _pkr("2000.00")
    assert november["unpaid_bill_outstanding"] == _pkr("2000.00")
    assert november["paid_bill_total"] == 0


def test_csv_exports_use_filtered_amounts(ready_db: Path) -> None:
    add_manual_income(
        category="sales",
        amount=_pkr("1500.00"),
        transaction_date="2026-12-07",
        description="Counter sales",
        db_path=ready_db,
    )
    add_manual_expense(
        category="salaries",
        amount=_pkr("400.00"),
        transaction_date="2026-11-15",
        description="Staff salaries",
        db_path=ready_db,
    )
    view = build_view(period="custom", start="2026-12-01", end="2026-12-31", db_path=ready_db)
    income = report_csv("income", view)
    assert "Income in period,1500.00" in income
    assert "All income,1500.00" in income
    assert "Counter sales" in income
    assert "Staff salaries" not in income
    assert income.count("1500.00") == 4

    expenses = report_csv("expenses", view)
    assert "Expenses in period,0.00" in expenses
    assert "All expenses,400.00" in expenses

    monthly = report_csv("monthly", view)
    assert "2026-12,1500.00,0.00,1500.00" in monthly
    assert "2026-11" not in monthly

    cash = report_csv("cash", view)
    assert "Available cash (current),1100.00" in cash
    assert "Net cash flow in period,1500.00" in cash
