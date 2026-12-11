"""Financial reset and the visible row actions."""

from pathlib import Path

import pytest

from database.connection import connect, trigger_names
from database.errors import ConflictError, DatabaseError
from database.initialization import initialize_database
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile, get_profile
from database.repositories.customer_repository import add_customer, delete_customer, get_customer
from database.repositories.invoice_repository import create_invoice
from database.repositories.payment_repository import delete_customer_payment
from database.services.catalog import dashboard, financial_reports
from database.services.data_reset import clear_financial_data
from database.services.financial_service import add_manual_income, record_bill_payment, record_customer_payment


def test_startup_leaves_financial_rows_in_place(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    initialize_database(ready_db)
    assert get_customer(customer["id"], db_path=ready_db)["name"] == "Hana Iqbal"
    with connect(ready_db) as connection:
        flag = connection.execute(
            "SELECT allow_reset FROM maintenance_state WHERE id = 1"
        ).fetchone()["allow_reset"]
    assert flag == 0


def test_reset_removes_financial_rows_and_keeps_profile_and_triggers(ready_db: Path) -> None:
    create_profile(
        business_name="Northwind Studio",
        opening_balance=to_minor_units("100000.00"),
        db_path=ready_db,
    )
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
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
        payment_date="2026-12-06",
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
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    add_manual_income(
        category="sales",
        description="Design retainer",
        amount=to_minor_units("8000.00"),
        transaction_date="2026-12-06",
        db_path=ready_db,
    )

    result = clear_financial_data(db_path=ready_db)
    assert result["business_profiles"] == 1
    assert get_profile(db_path=ready_db)["business_name"] == "Northwind Studio"
    assert get_profile(db_path=ready_db)["opening_balance"] == to_minor_units("100000.00")

    with connect(ready_db) as connection:
        for table in (
            "customers",
            "customer_invoices",
            "customer_payments",
            "bills",
            "bill_payments",
            "financial_transactions",
        ):
            assert connection.execute(f"SELECT COUNT(*) AS total FROM {table}").fetchone()["total"] == 0
        flag = connection.execute(
            "SELECT allow_reset FROM maintenance_state WHERE id = 1"
        ).fetchone()["allow_reset"]
        names = trigger_names(connection)
    assert flag == 0
    assert {
        "prevent_customer_delete",
        "prevent_invoice_delete",
        "prevent_bill_delete",
        "prevent_transaction_delete",
        "prevent_customer_payment_delete",
        "prevent_bill_payment_delete",
    } <= names

    snapshot = dashboard(db_path=ready_db)
    report = financial_reports(db_path=ready_db)
    summary = snapshot["summary"]
    assert summary["available_balance"] == to_minor_units("100000.00")
    assert summary["total_income"] == 0
    assert summary["total_expenses"] == 0
    assert summary["total_customer_outstanding"] == 0
    assert summary["total_bills_outstanding"] == 0
    assert snapshot["recent_transactions"] == []
    assert snapshot["upcoming_bills"] == []
    assert snapshot["overdue_bills"] == []
    assert report["summary"] == summary
    assert report["customer_payments"] == []

    kept = add_customer(name="After Reset", db_path=ready_db)
    with pytest.raises(ConflictError):
        delete_customer(kept["id"], db_path=ready_db)
    fresh_invoice = create_invoice(
        customer_id=kept["id"],
        invoice_number="INV-NEW",
        total_amount=to_minor_units("1000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    receipt = record_customer_payment(
        invoice_id=fresh_invoice["id"],
        amount=to_minor_units("100.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    with pytest.raises(ConflictError):
        delete_customer_payment(receipt["payment"]["id"], db_path=ready_db)


def test_reset_rolls_back_when_clearing_fails(ready_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    customer = add_customer(name="Keep Me", db_path=ready_db)
    create_profile(business_name="Northwind Studio", opening_balance=to_minor_units("500.00"), db_path=ready_db)

    def fail(_connection) -> None:
        raise RuntimeError("forced")

    monkeypatch.setattr("database.services.data_reset._delete_financial_rows", fail)
    with pytest.raises(DatabaseError, match="Nothing was removed"):
        clear_financial_data(db_path=ready_db)
    assert get_customer(customer["id"], db_path=ready_db)["name"] == "Keep Me"
    assert get_profile(db_path=ready_db)["opening_balance"] == to_minor_units("500.00")
    with connect(ready_db) as connection:
        flag = connection.execute(
            "SELECT allow_reset FROM maintenance_state WHERE id = 1"
        ).fetchone()["allow_reset"]
    assert flag == 0


def test_pages_expose_row_actions_and_the_reset_control() -> None:
    root = Path(__file__).resolve().parents[1]
    customers = (root / "ui" / "pages" / "customers.py").read_text(encoding="utf-8")
    transactions = (root / "ui" / "pages" / "transactions.py").read_text(encoding="utf-8")
    bills = (root / "ui" / "pages" / "bills.py").read_text(encoding="utf-8")
    settings = (root / "ui" / "pages" / "settings.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")
    assert 'st.button("Archive"' in customers
    assert 'st.button("Delete"' in customers
    assert "This invoice has receipts" in customers
    assert 'st.button("Edit"' in transactions
    assert 'st.button("Delete"' in transactions
    assert "belongs to a customer receipt or bill payment" in transactions
    assert 'st.button("Delete"' in bills
    assert "This bill has payments" in bills
    assert 'st.button(\n            "Clear All Financial Data"' in settings or 'st.button("Clear All Financial Data"' in settings
    assert "clear_financial_data()" not in app
