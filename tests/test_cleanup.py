"""Safe deletion, live reports, and the removal of demo financial figures."""

from pathlib import Path

import pytest

from database.errors import ConflictError, NotFoundError
from database.initialization import initialize_database
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill, delete_bill, get_bill
from database.repositories.customer_repository import add_customer, archive_customer, delete_customer, get_customer
from database.repositories.invoice_repository import create_invoice, delete_invoice, get_invoice
from database.repositories.payment_repository import delete_bill_payment, delete_customer_payment
from database.repositories.transaction_repository import delete_transaction, get_transaction
from database.services.catalog import customer_detail, dashboard, financial_reports, list_customer_views
from database.services.financial_service import (
    add_manual_expense,
    add_manual_income,
    record_bill_payment,
    record_customer_payment,
)
import ui.sample_data as sample_data


def test_demo_financial_records_are_absent_from_the_interface() -> None:
    removed = (
        "OVERVIEW_METRICS",
        "MONTHLY_FLOW",
        "HEALTH_ITEMS",
        "TRANSACTIONS",
        "RECENT_TRANSACTIONS",
        "CUSTOMERS",
        "BILLS",
        "UPCOMING_BILLS",
        "BILL_SUMMARY",
        "REPORTS",
    )
    for name in removed:
        assert not hasattr(sample_data, name)
    text = Path(sample_data.__file__).read_text(encoding="utf-8")
    assert "$" not in text
    pages = Path(sample_data.__file__).resolve().parents[1] / "ui" / "pages"
    for page in pages.glob("*.py"):
        source = page.read_text(encoding="utf-8")
        assert "OVERVIEW_METRICS" not in source
        assert "$48,250" not in source
        assert "from ui.sample_data import REPORTS" not in source


def test_empty_dashboard_and_reports_have_zero_stored_totals(ready_db: Path) -> None:
    snapshot = dashboard(db_path=ready_db)
    report = financial_reports(db_path=ready_db)
    assert snapshot["is_empty"] is True
    assert report["is_empty"] is True
    assert report["summary"]["available_balance"] == snapshot["summary"]["available_balance"] == 0
    assert report["income_by_category"] == []
    assert report["customer_payments"] == []


def test_customer_with_history_is_archived_and_cannot_be_deleted(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-KEEP",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    with pytest.raises(ConflictError, match="archived"):
        delete_customer(customer["id"], db_path=ready_db)
    archive_customer(customer["id"], db_path=ready_db)
    assert list_customer_views(db_path=ready_db) == []
    archived = list_customer_views(include_archived=True, db_path=ready_db)
    assert archived[0]["name"] == "Hana Iqbal"
    assert archived[0]["display_status"] == "Archived"
    detail = customer_detail(customer["id"], db_path=ready_db)
    assert detail["invoices"][0]["id"] == invoice["id"]
    assert detail["outstanding"] == to_minor_units("15000.00")
    assert get_customer(customer["id"], db_path=ready_db)["is_active"] == 0


def test_customer_without_history_still_cannot_be_deleted(ready_db: Path) -> None:
    customer = add_customer(name="Phase Check", db_path=ready_db)
    with pytest.raises(ConflictError, match="Archive"):
        delete_customer(customer["id"], db_path=ready_db)
    assert get_customer(customer["id"], db_path=ready_db)["name"] == "Phase Check"


def test_unpaid_invoice_deletion_updates_outstanding_and_leaves_cash(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-TEMP",
        total_amount=to_minor_units("1000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    initialize_database(ready_db)
    assert dashboard(db_path=ready_db)["summary"]["available_balance"] == 0
    assert dashboard(db_path=ready_db)["summary"]["total_customer_outstanding"] == to_minor_units("1000.00")
    delete_invoice(invoice["id"], db_path=ready_db)
    with pytest.raises(NotFoundError):
        get_invoice(invoice["id"], db_path=ready_db)
    after = dashboard(db_path=ready_db)["summary"]
    assert after["total_customer_outstanding"] == 0
    assert after["available_balance"] == 0


def test_invoice_with_a_payment_cannot_be_deleted(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-PAID",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    receipt = record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    with pytest.raises(ConflictError, match="payments"):
        delete_invoice(invoice["id"], db_path=ready_db)
    with pytest.raises(ConflictError, match="cannot be deleted"):
        delete_customer_payment(receipt["payment"]["id"], db_path=ready_db)
    with pytest.raises(ConflictError, match="cannot be deleted"):
        delete_transaction(receipt["transaction"]["id"], db_path=ready_db)
    assert get_invoice(invoice["id"], db_path=ready_db)["invoice_number"] == "INV-PAID"
    assert get_transaction(receipt["transaction"]["id"], db_path=ready_db)["amount"] == to_minor_units("5000.00")
    summary = dashboard(db_path=ready_db)["summary"]
    assert summary["available_balance"] == to_minor_units("5000.00")
    assert summary["total_customer_outstanding"] == to_minor_units("10000.00")
    assert len(financial_reports(db_path=ready_db)["customer_payments"]) == 1


def test_unpaid_bill_deletion_updates_pending_bills_and_leaves_cash(ready_db: Path) -> None:
    bill = create_bill(
        bill_number="BILL-TEMP",
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units("800.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    assert dashboard(db_path=ready_db)["summary"]["total_bills_outstanding"] == to_minor_units("800.00")
    delete_bill(bill["id"], db_path=ready_db)
    with pytest.raises(NotFoundError):
        get_bill(bill["id"], db_path=ready_db)
    after = dashboard(db_path=ready_db)["summary"]
    assert after["total_bills_outstanding"] == 0
    assert after["available_balance"] == 0


def test_bill_with_a_payment_cannot_be_deleted(ready_db: Path) -> None:
    bill = create_bill(
        bill_number="BILL-PAID",
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units("8000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    payment = record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    with pytest.raises(ConflictError, match="payments"):
        delete_bill(bill["id"], db_path=ready_db)
    with pytest.raises(ConflictError, match="cannot be deleted"):
        delete_bill_payment(payment["payment"]["id"], db_path=ready_db)
    with pytest.raises(ConflictError, match="cannot be deleted"):
        delete_transaction(payment["transaction"]["id"], db_path=ready_db)
    summary = dashboard(db_path=ready_db)["summary"]
    assert summary["available_balance"] == -to_minor_units("2000.00")
    assert summary["total_bills_outstanding"] == to_minor_units("6000.00")
    assert get_bill(bill["id"], db_path=ready_db)["bill_number"] == "BILL-PAID"


def test_dashboard_follows_income_expenses_payments_and_eligible_deletions(ready_db: Path) -> None:
    income = add_manual_income(
        category="sales",
        description="Design retainer",
        amount=to_minor_units("8000.00"),
        transaction_date="2026-12-06",
        db_path=ready_db,
    )
    after_income = dashboard(db_path=ready_db)["summary"]
    assert after_income["total_income"] == to_minor_units("8000.00")
    assert after_income["available_balance"] == to_minor_units("8000.00")

    expense = add_manual_expense(
        category="warehouse_rent",
        description="December rent",
        amount=to_minor_units("3000.00"),
        transaction_date="2026-12-06",
        db_path=ready_db,
    )
    after_expense = dashboard(db_path=ready_db)["summary"]
    assert after_expense["total_expenses"] == to_minor_units("3000.00")
    assert after_expense["available_balance"] == to_minor_units("5000.00")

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
    after_payments = dashboard(db_path=ready_db)["summary"]
    assert after_payments["total_income"] == to_minor_units("13000.00")
    assert after_payments["total_expenses"] == to_minor_units("5000.00")
    assert after_payments["available_balance"] == to_minor_units("8000.00")
    assert after_payments["total_customer_outstanding"] == to_minor_units("10000.00")
    assert after_payments["total_bills_outstanding"] == to_minor_units("6000.00")

    delete_transaction(income["id"], db_path=ready_db)
    delete_transaction(expense["id"], db_path=ready_db)
    with pytest.raises(NotFoundError):
        get_transaction(income["id"], db_path=ready_db)
    after_delete = dashboard(db_path=ready_db)["summary"]
    report = financial_reports(db_path=ready_db)
    assert after_delete["total_income"] == to_minor_units("5000.00")
    assert after_delete["total_expenses"] == to_minor_units("2000.00")
    assert after_delete["available_balance"] == to_minor_units("3000.00")
    assert after_delete["total_customer_outstanding"] == to_minor_units("10000.00")
    assert after_delete["total_bills_outstanding"] == to_minor_units("6000.00")
    assert report["summary"] == after_delete
    assert report["customer_payments"][0]["invoice_number"] == "INV-15"
