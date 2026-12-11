"""Customer receipts and their income transactions."""

from pathlib import Path

import pytest

from database.constants import INVOICE_OVERDUE, INVOICE_PAID, INVOICE_PARTIAL
from database.errors import ConflictError, ValidationError
from database.money import to_minor_units
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice
from database.repositories.payment_repository import list_customer_payments, list_payment_history
from database.repositories.transaction_repository import list_transactions
from database.services.financial_service import (
    calculate_available_balance,
    calculate_total_income,
    describe_invoice,
    record_customer_payment,
)


def _invoice(ready_db: Path, amount: str = "15000.00", number: str = "INV-15") -> dict:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    return create_invoice(
        customer_id=customer["id"],
        invoice_number=number,
        total_amount=to_minor_units(amount),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )


def test_full_customer_payment(ready_db: Path) -> None:
    invoice = _invoice(ready_db, "15000.00", "INV-FULL")
    result = record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("15000.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    assert result["outstanding"] == 0
    assert result["transaction"]["transaction_type"] == "income"
    assert result["payment"]["financial_transaction_id"] == result["transaction"]["id"]
    described = describe_invoice(invoice["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["status"] == INVOICE_PAID
    assert calculate_total_income(db_path=ready_db) == to_minor_units("15000.00")
    assert calculate_available_balance(db_path=ready_db) == to_minor_units("15000.00")


def test_partial_and_multiple_customer_payments(ready_db: Path) -> None:
    invoice = _invoice(ready_db, "15000.00", "INV-PART")
    record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    second = record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("4000.00"),
        payment_date="2026-12-12",
        db_path=ready_db,
    )
    assert second["outstanding"] == to_minor_units("6000.00")
    payments = list_customer_payments(invoice["id"], db_path=ready_db)
    assert len(payments) == 2
    described = describe_invoice(invoice["id"], as_of="2026-12-15", db_path=ready_db)
    assert described["status"] == INVOICE_PARTIAL
    assert described["outstanding"] == to_minor_units("6000.00")
    history = list_payment_history(db_path=ready_db)
    assert len(history["customer_payments"]) == 2


def test_customer_payment_outstanding_example(ready_db: Path) -> None:
    invoice = _invoice(ready_db, "15000.00", "INV-EXAMPLE")
    record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-07",
        db_path=ready_db,
    )
    described = describe_invoice(invoice["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["outstanding"] == to_minor_units("10000.00")


def test_overdue_invoice_keeps_a_remaining_balance(ready_db: Path) -> None:
    invoice = _invoice(ready_db, "15000.00", "INV-LATE")
    record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-07",
        db_path=ready_db,
    )
    described = describe_invoice(invoice["id"], as_of="2026-12-21", db_path=ready_db)
    assert described["status"] == INVOICE_OVERDUE
    assert described["outstanding"] == to_minor_units("10000.00")


def test_customer_overpayment_is_rejected_without_a_transaction(ready_db: Path) -> None:
    invoice = _invoice(ready_db, "15000.00", "INV-OVER")
    with pytest.raises(ValidationError):
        record_customer_payment(
            invoice_id=invoice["id"],
            amount=to_minor_units("15000.01"),
            payment_date="2026-12-08",
            db_path=ready_db,
        )
    assert list_transactions(db_path=ready_db) == []
    assert describe_invoice(invoice["id"], db_path=ready_db)["outstanding"] == to_minor_units("15000.00")


def test_customer_payment_rolls_back_when_the_payment_row_fails(ready_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    invoice = _invoice(ready_db, "15000.00", "INV-ATOMIC")

    def fail_insert(*_args, **_kwargs):
        raise ConflictError("payment row failed")

    monkeypatch.setattr(
        "database.services.financial_service.payment_repository.insert_customer_payment",
        fail_insert,
    )
    with pytest.raises(ConflictError):
        record_customer_payment(
            invoice_id=invoice["id"],
            amount=to_minor_units("5000.00"),
            payment_date="2026-12-08",
            db_path=ready_db,
        )
    assert list_transactions(db_path=ready_db) == []
    assert list_customer_payments(invoice["id"], db_path=ready_db) == []
