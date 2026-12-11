"""Bills and bill balances."""

from pathlib import Path

from database.constants import BILL_PAID, BILL_PARTIAL, BILL_PENDING
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill, get_bill, update_bill
from database.repositories.business_repository import create_profile
from database.services.financial_service import (
    calculate_available_balance,
    describe_bill,
    list_bills_by_status,
    record_bill_payment,
)


def _electricity_bill(ready_db: Path, amount: str = "8000.00", number: str = "BILL-ELEC") -> dict:
    return create_bill(
        bill_number=number,
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units(amount),
        issue_date="2026-12-01",
        due_date="2026-12-20",
        db_path=ready_db,
    )


def test_bill_creation_and_pending_balance(ready_db: Path) -> None:
    bill = _electricity_bill(ready_db)
    described = describe_bill(bill["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["outstanding"] == to_minor_units("8000.00")
    assert described["status"] == BILL_PENDING
    assert get_bill(bill["id"], db_path=ready_db)["vendor_name"] == "City Power"
    create_profile(business_name="Northwind Studio", opening_balance=to_minor_units("100000.00"), db_path=ready_db)
    assert calculate_available_balance(db_path=ready_db) == to_minor_units("100000.00")


def test_partial_bill_payment_reduces_the_remaining_amount(ready_db: Path) -> None:
    bill = _electricity_bill(ready_db)
    result = record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-08",
        db_path=ready_db,
    )
    assert result["outstanding"] == to_minor_units("6000.00")
    described = describe_bill(bill["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["status"] == BILL_PARTIAL
    assert described["outstanding"] == to_minor_units("6000.00")


def test_multiple_bill_payments_can_clear_the_balance(ready_db: Path) -> None:
    bill = _electricity_bill(ready_db, amount="8000.00", number="BILL-FULL")
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("3000.00"),
        payment_date="2026-12-05",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-09",
        db_path=ready_db,
    )
    described = describe_bill(bill["id"], as_of="2026-12-10", db_path=ready_db)
    assert described["outstanding"] == 0
    assert described["status"] == BILL_PAID


def test_bills_can_be_filtered_by_status(ready_db: Path) -> None:
    pending = _electricity_bill(ready_db, number="BILL-OPEN")
    partial = create_bill(
        bill_number="BILL-PART",
        vendor_name="Harbor Property",
        category="warehouse_rent",
        total_amount=to_minor_units("20000.00"),
        issue_date="2026-12-01",
        due_date="2026-12-25",
        db_path=ready_db,
    )
    record_bill_payment(
        bill_id=partial["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-12-06",
        db_path=ready_db,
    )
    pending_ids = [row["id"] for row in list_bills_by_status("Pending", as_of="2026-12-10", db_path=ready_db)]
    partial_ids = [row["id"] for row in list_bills_by_status("Partial", as_of="2026-12-10", db_path=ready_db)]
    assert pending_ids == [pending["id"]]
    assert partial_ids == [partial["id"]]


def test_bill_notes_can_be_updated(ready_db: Path) -> None:
    bill = _electricity_bill(ready_db, number="BILL-NOTE")
    updated = update_bill(bill["id"], notes="Meter reading checked", db_path=ready_db)
    assert updated["notes"] == "Meter reading checked"
