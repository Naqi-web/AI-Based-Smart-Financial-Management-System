"""Cash balance rules, including the Phase 2 worked example."""

from decimal import Decimal
from pathlib import Path

from database.money import from_minor_units, to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile, get_profile, update_profile
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice
from database.repositories.transaction_repository import list_transactions
from database.seed import seed_demo_profile
from database.services.financial_service import (
    calculate_available_balance,
    calculate_cash_flow_summary,
    calculate_monthly_income_and_expenses,
    calculate_total_bills_outstanding,
    calculate_total_customer_outstanding,
    calculate_total_expenses,
    calculate_total_income,
    customer_outstanding,
    describe_bill,
    describe_invoice,
    record_bill_payment,
    record_customer_payment,
)


def test_business_profile_can_be_created_and_updated(ready_db: Path) -> None:
    created = create_profile(
        business_name="Northwind Studio",
        owner_name="Amina Khan",
        opening_balance=to_minor_units("100000.00"),
        db_path=ready_db,
    )
    assert created["currency"] == "PKR"
    assert get_profile(db_path=ready_db)["business_name"] == "Northwind Studio"
    updated = update_profile(phone="03001112222", db_path=ready_db)
    assert updated["phone"] == "03001112222"
    assert updated["opening_balance"] == to_minor_units("100000.00")
    assert list_transactions(db_path=ready_db) == []


def test_worked_cash_balance_counts_each_payment_once(ready_db: Path) -> None:
    create_profile(
        business_name="Northwind Studio",
        opening_balance=to_minor_units("100000.00"),
        db_path=ready_db,
    )
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    receipt_invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-30",
        total_amount=to_minor_units("30000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    record_customer_payment(
        invoice_id=receipt_invoice["id"],
        amount=to_minor_units("30000.00"),
        payment_date="2026-12-04",
        db_path=ready_db,
    )
    rent = create_bill(
        bill_number="BILL-RENT",
        vendor_name="Harbor Property",
        category="warehouse_rent",
        total_amount=to_minor_units("20000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-15",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=rent["id"],
        amount=to_minor_units("20000.00"),
        payment_date="2026-12-05",
        db_path=ready_db,
    )
    electricity = create_bill(
        bill_number="BILL-POWER",
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units("5000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-18",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=electricity["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )

    assert from_minor_units(calculate_available_balance(db_path=ready_db)) == Decimal("105000.00")
    assert calculate_total_income(db_path=ready_db) == to_minor_units("30000.00")
    assert calculate_total_expenses(db_path=ready_db) == to_minor_units("25000.00")
    assert len(list_transactions(db_path=ready_db)) == 3
    monthly = calculate_monthly_income_and_expenses(db_path=ready_db)
    assert monthly == [
        {
            "month": "2026-12",
            "income": to_minor_units("30000.00"),
            "expenses": to_minor_units("25000.00"),
            "net": to_minor_units("5000.00"),
        }
    ]
    summary = calculate_cash_flow_summary(db_path=ready_db)
    assert summary["available_balance"] == to_minor_units("105000.00")
    assert summary["opening_balance"] == to_minor_units("100000.00")


def test_separate_invoice_and_bill_balances(ready_db: Path) -> None:
    customer = add_customer(name="Owen Blake", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-15",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-07",
        db_path=ready_db,
    )
    bill = create_bill(
        bill_number="BILL-ELEC",
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units("8000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-09",
        db_path=ready_db,
    )

    assert describe_invoice(invoice["id"], as_of="2026-12-10", db_path=ready_db)["outstanding"] == to_minor_units("10000.00")
    assert customer_outstanding(customer["id"], db_path=ready_db) == to_minor_units("10000.00")
    assert calculate_total_customer_outstanding(db_path=ready_db) == to_minor_units("10000.00")
    assert describe_bill(bill["id"], as_of="2026-12-10", db_path=ready_db)["outstanding"] == to_minor_units("6000.00")
    assert calculate_total_bills_outstanding(db_path=ready_db) == to_minor_units("6000.00")
    assert calculate_total_income(db_path=ready_db) == to_minor_units("5000.00")
    assert calculate_total_expenses(db_path=ready_db) == to_minor_units("2000.00")


def test_seed_profile_is_not_duplicated(isolate_database: Path) -> None:
    first = seed_demo_profile(db_path=isolate_database)
    second = seed_demo_profile(db_path=isolate_database)
    assert first["id"] == second["id"] == 1
    assert second["business_name"] == "Northwind Studio"
    assert list_transactions(db_path=isolate_database) == []
