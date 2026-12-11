"""Customer and invoice records."""

from pathlib import Path

import pytest

from database.errors import ConflictError, NotFoundError
from database.money import to_minor_units
from database.repositories.business_repository import create_profile
from database.repositories.customer_repository import (
    add_customer,
    archive_customer,
    get_customer,
    search_customers,
    update_customer,
)
from database.repositories.invoice_repository import (
    create_invoice,
    get_invoice,
    list_customer_invoices,
    outstanding_amount,
    update_invoice,
)
from database.repositories.transaction_repository import list_transactions
from database.services.financial_service import describe_invoice


def test_customer_creation_update_and_search(ready_db: Path) -> None:
    created = add_customer(
        name="Hana Iqbal",
        phone="03001234567",
        email="hana@northwind.example",
        db_path=ready_db,
    )
    assert created["id"] > 0
    updated = update_customer(created["id"], phone="03007654321", db_path=ready_db)
    assert updated["phone"] == "03007654321"
    found = search_customers("northwind", db_path=ready_db)
    assert [row["id"] for row in found] == [created["id"]]
    assert get_customer(created["id"], db_path=ready_db)["name"] == "Hana Iqbal"


def test_missing_customer_is_rejected(ready_db: Path) -> None:
    with pytest.raises(NotFoundError):
        get_customer(404, db_path=ready_db)


def test_invoice_belongs_to_the_customer_and_does_not_record_cash(ready_db: Path) -> None:
    customer = add_customer(name="Priya Shah", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-15",
        description="Workshop fees",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    assert invoice["customer_id"] == customer["id"]
    assert list_customer_invoices(customer["id"], db_path=ready_db)[0]["invoice_number"] == "INV-15"
    assert outstanding_amount(invoice["id"], db_path=ready_db) == to_minor_units("15000.00")
    assert list_transactions(db_path=ready_db) == []


def test_invalid_customer_cannot_receive_an_invoice(ready_db: Path) -> None:
    with pytest.raises(NotFoundError):
        create_invoice(
            customer_id=404,
            invoice_number="INV-404",
            total_amount=to_minor_units("100.00"),
            issue_date="2026-12-01",
            due_date="2026-12-10",
            db_path=ready_db,
        )


def test_duplicate_invoice_number_is_rejected(ready_db: Path) -> None:
    customer = add_customer(name="Marco Diaz", db_path=ready_db)
    create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-1",
        total_amount=to_minor_units("50.00"),
        issue_date="2026-12-01",
        due_date="2026-12-10",
        db_path=ready_db,
    )
    with pytest.raises(ConflictError):
        create_invoice(
            customer_id=customer["id"],
            invoice_number="INV-1",
            total_amount=to_minor_units("75.00"),
            issue_date="2026-12-02",
            due_date="2026-12-12",
            db_path=ready_db,
        )


def test_archived_customer_remains_available_but_cannot_take_a_new_invoice(ready_db: Path) -> None:
    customer = add_customer(name="Lena Ortiz", db_path=ready_db)
    archived = archive_customer(customer["id"], db_path=ready_db)
    assert archived["is_active"] == 0
    assert get_customer(customer["id"], db_path=ready_db)["name"] == "Lena Ortiz"
    with pytest.raises(ConflictError):
        create_invoice(
            customer_id=customer["id"],
            invoice_number="INV-ARCH",
            total_amount=to_minor_units("20.00"),
            issue_date="2026-12-01",
            due_date="2026-12-10",
            db_path=ready_db,
        )


def test_invoice_notes_can_be_updated(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-NOTE",
        total_amount=to_minor_units("80.00"),
        issue_date="2026-12-01",
        due_date="2026-12-15",
        db_path=ready_db,
    )
    updated = update_invoice(invoice["id"], notes="Corrected description", db_path=ready_db)
    assert updated["notes"] == "Corrected description"
    assert get_invoice(invoice["id"], db_path=ready_db)["total_amount"] == to_minor_units("80.00")


def test_unpaid_invoice_status(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    invoice = create_invoice(
        customer_id=customer["id"],
        invoice_number="INV-OPEN",
        total_amount=to_minor_units("15000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )
    described = describe_invoice(invoice["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["status"] == "Unpaid"
    assert described["outstanding"] == to_minor_units("15000.00")
    create_profile(business_name="Northwind Studio", opening_balance=to_minor_units("100000.00"), db_path=ready_db)
    from database.services.financial_service import calculate_available_balance

    assert calculate_available_balance(db_path=ready_db) == to_minor_units("100000.00")
