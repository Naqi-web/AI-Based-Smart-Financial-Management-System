"""Application-facing behaviour used by the financial pages."""

from decimal import Decimal
from pathlib import Path

import pytest

from database.errors import ConflictError, ValidationError
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile
from database.repositories.customer_repository import add_customer, archive_customer, update_customer
from database.repositories.invoice_repository import create_invoice
from database.repositories.transaction_repository import get_transaction, update_transaction
from database.services.catalog import (
    customer_detail,
    dashboard,
    invoice_detail,
    list_bill_views,
    list_customer_views,
    list_invoice_views,
    list_transaction_views,
)
from database.services.financial_service import (
    add_manual_expense,
    add_manual_income,
    record_bill_payment,
    record_customer_payment,
)
from ui.formatting import parse_amount


def test_pages_import() -> None:
    import ui.pages.bills
    import ui.pages.customers
    import ui.pages.insights
    import ui.pages.settings
    import ui.pages.overview
    import ui.pages.transactions

    assert callable(ui.pages.customers.render)
    assert callable(ui.pages.transactions.render)
    assert callable(ui.pages.bills.render)
    assert callable(ui.pages.overview.render)


def test_amount_entry_accepts_grouped_rupees_and_rejects_extra_precision() -> None:
    assert parse_amount("1,500.00") == 150000
    with pytest.raises(ValidationError):
        parse_amount("10.005")
    with pytest.raises(ValidationError):
        parse_amount("")


def test_customer_email_must_look_like_an_address(ready_db: Path) -> None:
    with pytest.raises(ValidationError):
        add_customer(name="Hana Iqbal", email="not-an-email", db_path=ready_db)
    saved = add_customer(name="  Hana Iqbal  ", email="hana@northwind.example", db_path=ready_db)
    assert saved["name"] == "Hana Iqbal"
    assert saved["email"] == "hana@northwind.example"


def test_customer_views_cover_edit_search_archive_and_outstanding(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", phone="03001112222", email="hana@northwind.example", db_path=ready_db)
    update_customer(customer["id"], phone="03002223333", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-15",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    found = list_customer_views(query="northwind", db_path=ready_db)
    assert found[0]["phone"] == "03002223333"
    assert found[0]["outstanding"] == to_minor_units("15000.00")
    assert found[0]["display_status"] == "Outstanding"
    detail = customer_detail(customer["id"], as_of="2026-12-10", db_path=ready_db)
    assert detail["unpaid_invoices"] == 1
    assert detail["invoices"][0]["status"] == "Unpaid"
    assert invoice_detail(invoice["id"], as_of="2026-12-10", db_path=ready_db)["outstanding"] == to_minor_units("15000.00")

    archive_customer(customer["id"], db_path=ready_db)
    assert list_customer_views(db_path=ready_db) == []
    archived = list_customer_views(include_archived=True, db_path=ready_db)
    assert archived[0]["display_status"] == "Archived"
    assert archived[0]["outstanding"] == to_minor_units("15000.00")


def test_invoice_views_reject_an_invalid_invoice_and_show_remaining_balance(ready_db: Path) -> None:
    customer = add_customer(name="Owen Blake", db_path=ready_db)
    with pytest.raises(ValidationError):
        create_invoice(
            customer_id=customer["id"],
            invoice_number="INV-BAD",
            total_amount=to_minor_units("100.00"),
            issue_date="2026-12-20",
            due_date="2026-12-01",
            db_path=ready_db,
        )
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
    views = list_invoice_views(status="Partial", as_of="2026-12-10", db_path=ready_db)
    assert len(views) == 1
    assert views[0]["outstanding"] == to_minor_units("10000.00")
    assert views[0]["customer_name"] == "Owen Blake"
    overdue = list_invoice_views(status="Overdue", as_of="2026-12-21", db_path=ready_db)
    assert overdue[0]["outstanding"] == to_minor_units("10000.00")


def test_transaction_views_filter_and_manual_edits_change_cash_once(ready_db: Path) -> None:
    create_profile(business_name="Northwind Studio", opening_balance=to_minor_units("100000.00"), db_path=ready_db)
    income = add_manual_income(
        category="services",
        description="Design work",
        amount=to_minor_units("30000.00"),
        transaction_date="2026-12-04",
        db_path=ready_db,
    )
    add_manual_expense(
        category="warehouse_rent",
        description="December rent",
        amount=to_minor_units("20000.00"),
        transaction_date="2026-12-05",
        db_path=ready_db,
    )
    income_only = list_transaction_views(transaction_type="income", query="design", db_path=ready_db)
    assert [row["id"] for row in income_only] == [income["id"]]
    assert income_only[0]["editable"] is True

    update_transaction(income["id"], amount=to_minor_units("25000.00"), db_path=ready_db)
    updated = get_transaction(income["id"], db_path=ready_db)
    assert updated["amount"] == to_minor_units("25000.00")
    assert dashboard(db_path=ready_db)["summary"]["available_balance"] == to_minor_units("105000.00")
    assert len(list_transaction_views(db_path=ready_db)) == 2


def test_linked_payment_transaction_cannot_be_edited(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-30",
        total_amount=to_minor_units("30000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    receipt = record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("30000.00"),
        payment_date="2026-12-04",
        db_path=ready_db,
    )
    with pytest.raises(ConflictError):
        update_transaction(receipt["transaction"]["id"], amount=to_minor_units("1.00"), db_path=ready_db)
    assert get_transaction(receipt["transaction"]["id"], db_path=ready_db)["amount"] == to_minor_units("30000.00")
    assert list_transaction_views(db_path=ready_db)[0]["editable"] is False


def test_bill_views_show_status_and_remaining_balance(ready_db: Path) -> None:
    bill = create_bill(
        bill_number="BILL-ELEC",
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units("8000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    pending = list_bill_views(status="Pending", category="electricity", as_of="2026-12-10", db_path=ready_db)
    assert pending[0]["outstanding"] == to_minor_units("8000.00")
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-09",
        db_path=ready_db,
    )
    partial = list_bill_views(status="Partial", as_of="2026-12-10", db_path=ready_db)
    assert partial[0]["outstanding"] == to_minor_units("6000.00")
    overdue = list_bill_views(due_from="2026-12-18", due_to="2026-12-20", status="Overdue", as_of="2026-12-21", db_path=ready_db)
    assert overdue[0]["outstanding"] == to_minor_units("6000.00")


def test_second_full_payment_is_rejected_and_cash_moves_once(ready_db: Path) -> None:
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
        amount=to_minor_units("15000.00"),
        payment_date="2026-12-08",
        db_path=ready_db,
    )
    with pytest.raises(ValidationError):
        record_customer_payment(
            invoice_id=invoice["id"],
            amount=to_minor_units("1.00"),
            payment_date="2026-12-09",
            db_path=ready_db,
        )
    snapshot = dashboard(as_of="2026-12-10", db_path=ready_db)
    assert snapshot["summary"]["total_income"] == to_minor_units("15000.00")
    assert len(snapshot["recent_transactions"]) == 1
    assert len(snapshot["recent_customer_payments"]) == 1


def test_dashboard_is_empty_until_records_exist(ready_db: Path) -> None:
    snapshot = dashboard(db_path=ready_db)
    assert snapshot["is_empty"] is True
    assert snapshot["summary"]["available_balance"] == 0
    assert snapshot["recent_transactions"] == []
    assert snapshot["upcoming_bills"] == []
    assert snapshot["overdue_bills"] == []


def test_unpaid_invoice_and_bill_do_not_change_available_cash(ready_db: Path) -> None:
    create_profile(business_name="Northwind Studio", opening_balance=to_minor_units("100000.00"), db_path=ready_db)
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-15",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    bill = create_bill(
        bill_number="BILL-ELEC",
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units("8000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-18",
        db_path=ready_db,
    )
    before_payment = dashboard(as_of="2026-12-10", db_path=ready_db)
    assert before_payment["summary"]["available_balance"] == to_minor_units("100000.00")
    assert before_payment["summary"]["total_customer_outstanding"] == to_minor_units("15000.00")
    assert before_payment["summary"]["total_bills_outstanding"] == to_minor_units("8000.00")
    assert before_payment["is_empty"] is False

    record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-07",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-09",
        db_path=ready_db,
    )
    after_payment = dashboard(as_of="2026-12-10", db_path=ready_db)
    assert after_payment["summary"]["available_balance"] == to_minor_units("103000.00")
    assert after_payment["summary"]["total_income"] == to_minor_units("5000.00")
    assert after_payment["summary"]["total_expenses"] == to_minor_units("2000.00")
    assert after_payment["summary"]["total_customer_outstanding"] == to_minor_units("10000.00")
    assert after_payment["summary"]["total_bills_outstanding"] == to_minor_units("6000.00")
    assert Decimal(after_payment["summary"]["monthly"][0]["net"]) == to_minor_units("3000.00")
    assert len(after_payment["recent_transactions"]) == 2
    assert len(after_payment["recent_customer_payments"]) == 1
    assert after_payment["upcoming_bills"][0]["outstanding"] == to_minor_units("6000.00")
