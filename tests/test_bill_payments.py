"""Bill payments and their expense transactions."""

from pathlib import Path

import pytest

from database.constants import BILL_OVERDUE
from database.errors import ConflictError, ValidationError
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.payment_repository import list_bill_payments
from database.repositories.transaction_repository import list_transactions
from database.services.financial_service import (
    calculate_available_balance,
    calculate_total_expenses,
    describe_bill,
    record_bill_payment,
)


def _bill(ready_db: Path, amount: str = "8000.00", number: str = "BILL-8") -> dict:
    return create_bill(
        bill_number=number,
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units(amount),
        issue_date="2026-12-01",
        due_date="2026-12-18",
        db_path=ready_db,
    )


def test_bill_payment_example_leaves_six_thousand_outstanding(ready_db: Path) -> None:
    bill = _bill(ready_db)
    result = record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-09",
        db_path=ready_db,
    )
    assert result["outstanding"] == to_minor_units("6000.00")
    assert result["transaction"]["transaction_type"] == "expense"
    assert result["transaction"]["category"] == "electricity"
    assert result["payment"]["financial_transaction_id"] == result["transaction"]["id"]
    described = describe_bill(bill["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["outstanding"] == to_minor_units("6000.00")
    assert calculate_total_expenses(db_path=ready_db) == to_minor_units("2000.00")
    assert calculate_available_balance(db_path=ready_db) == -to_minor_units("2000.00")


def test_multiple_bill_payments_and_history(ready_db: Path) -> None:
    bill = _bill(ready_db, "8000.00", "BILL-MULTI")
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("1000.00"),
        payment_date="2026-12-04",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("1000.00"),
        payment_date="2026-12-11",
        db_path=ready_db,
    )
    payments = list_bill_payments(bill["id"], db_path=ready_db)
    assert len(payments) == 2
    assert describe_bill(bill["id"], as_of="2026-12-12", db_path=ready_db)["outstanding"] == to_minor_units("6000.00")


def test_unpaid_bill_becomes_overdue_after_the_due_date(ready_db: Path) -> None:
    bill = _bill(ready_db, number="BILL-LATE")
    described = describe_bill(bill["id"], as_of="2026-12-19", db_path=ready_db)
    assert described["status"] == BILL_OVERDUE
    assert described["outstanding"] == to_minor_units("8000.00")


def test_bill_overpayment_is_rejected(ready_db: Path) -> None:
    bill = _bill(ready_db, number="BILL-OVER")
    with pytest.raises(ValidationError):
        record_bill_payment(
            bill_id=bill["id"],
            amount=to_minor_units("8000.01"),
            payment_date="2026-12-09",
            db_path=ready_db,
        )
    assert list_transactions(db_path=ready_db) == []


def test_bill_payment_rolls_back_when_the_payment_row_fails(ready_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bill = _bill(ready_db, number="BILL-ATOMIC")

    def fail_insert(*_args, **_kwargs):
        raise ConflictError("payment row failed")

    monkeypatch.setattr(
        "database.services.financial_service.payment_repository.insert_bill_payment",
        fail_insert,
    )
    with pytest.raises(ConflictError):
        record_bill_payment(
            bill_id=bill["id"],
            amount=to_minor_units("2000.00"),
            payment_date="2026-12-09",
            db_path=ready_db,
        )
    assert list_transactions(db_path=ready_db) == []
    assert list_bill_payments(bill["id"], db_path=ready_db) == []
