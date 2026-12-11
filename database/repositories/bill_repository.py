"""Bills owed by the business. Creating a bill does not record a cash expense."""

from pathlib import Path

from database.connection import IntegrityError, connect
from database.constants import BILL_CATEGORIES
from database.errors import ConflictError, NotFoundError
from database.repositories._common import as_dict, rows, translate_integrity_error, utc_now
from database.validation import (
    require_choice,
    require_date,
    require_date_order,
    require_minor_amount,
    require_text,
)


def create_bill(
    *,
    bill_number: str,
    vendor_name: str,
    category: str,
    total_amount: int,
    issue_date: str,
    due_date: str,
    description: str = "",
    notes: str = "",
    db_path: Path | None = None,
) -> dict:
    """Insert a bill."""
    payload = _bill_values(
        bill_number=bill_number,
        vendor_name=vendor_name,
        category=category,
        total_amount=total_amount,
        issue_date=issue_date,
        due_date=due_date,
        description=description,
        notes=notes,
    )
    now = utc_now()
    with connect(db_path) as connection:
        try:
            cursor = connection.execute(
                """
                INSERT INTO bills (
                    bill_number, vendor_name, category, description, total_amount,
                    issue_date, due_date, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["bill_number"],
                    payload["vendor_name"],
                    payload["category"],
                    payload["description"],
                    payload["total_amount"],
                    payload["issue_date"],
                    payload["due_date"],
                    payload["notes"],
                    now,
                    now,
                ),
            )
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
        bill_id = cursor.lastrowid
    return get_bill(bill_id, db_path=db_path)


def list_bills(*, db_path: Path | None = None) -> list[dict]:
    """Return every bill."""
    with connect(db_path) as connection:
        return list_bills_on(connection)


def list_bills_on(connection) -> list[dict]:
    """Return every bill using an open connection."""
    return rows(connection.execute("SELECT * FROM bills ORDER BY due_date, id"))


def get_bill(bill_id: int, *, db_path: Path | None = None, connection=None) -> dict:
    """Return one bill."""
    if connection is not None:
        return _require(connection, bill_id)
    with connect(db_path) as own:
        return _require(own, bill_id)


def update_bill(
    bill_id: int,
    *,
    vendor_name: str | None = None,
    category: str | None = None,
    description: str | None = None,
    total_amount: int | None = None,
    issue_date: str | None = None,
    due_date: str | None = None,
    notes: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Update a bill without dropping its total below payments already made."""
    current = get_bill(bill_id, db_path=db_path)
    paid = allocated_payments(bill_id, db_path=db_path)
    new_total = current["total_amount"] if total_amount is None else require_minor_amount(total_amount)
    if new_total < paid:
        raise ConflictError("Bill total cannot be less than payments already made.")
    payload = _bill_values(
        bill_number=current["bill_number"],
        vendor_name=current["vendor_name"] if vendor_name is None else vendor_name,
        category=current["category"] if category is None else category,
        total_amount=new_total,
        issue_date=current["issue_date"] if issue_date is None else issue_date,
        due_date=current["due_date"] if due_date is None else due_date,
        description=current["description"] if description is None else description,
        notes=current["notes"] if notes is None else notes,
    )
    with connect(db_path) as connection:
        connection.execute(
            """
            UPDATE bills
            SET vendor_name = ?, category = ?, description = ?, total_amount = ?,
                issue_date = ?, due_date = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload["vendor_name"],
                payload["category"],
                payload["description"],
                payload["total_amount"],
                payload["issue_date"],
                payload["due_date"],
                payload["notes"],
                utc_now(),
                bill_id,
            ),
        )
    return get_bill(bill_id, db_path=db_path)


def delete_bill(bill_id: int, *, db_path: Path | None = None) -> dict:
    """Delete a bill that has no payments. Paid history stays in place."""
    blocked = (
        "This bill has payments, so it cannot be deleted. "
        "The payments and the expense transaction they created stay on record."
    )
    bill = get_bill(bill_id, db_path=db_path)
    if allocated_payments(bill_id, db_path=db_path) > 0:
        raise ConflictError(blocked)
    with connect(db_path) as connection:
        if int(bill["total_amount"]) - _outstanding(connection, bill_id) > 0:
            raise ConflictError(blocked)
        try:
            connection.execute("DELETE FROM bills WHERE id = ?", (bill_id,))
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
    return bill


def outstanding_amount(bill_id: int, *, db_path: Path | None = None, connection=None) -> int:
    """Return the unpaid portion of a bill, in paisa."""
    if connection is not None:
        return _outstanding(connection, bill_id)
    with connect(db_path) as own:
        return _outstanding(own, bill_id)


def allocated_payments(bill_id: int, *, db_path: Path | None = None) -> int:
    """Return the sum of payments made against a bill."""
    bill = get_bill(bill_id, db_path=db_path)
    return int(bill["total_amount"]) - outstanding_amount(bill_id, db_path=db_path)


def _outstanding(connection, bill_id: int) -> int:
    bill = _require(connection, bill_id)
    paid = connection.execute(
        "SELECT COALESCE(SUM(amount), 0) AS paid FROM bill_payments WHERE bill_id = ?",
        (bill_id,),
    ).fetchone()["paid"]
    return int(bill["total_amount"]) - int(paid)


def _require(connection, bill_id: int) -> dict:
    row = connection.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
    found = as_dict(row)
    if found is None:
        raise NotFoundError("Bill not found.")
    return found


def _bill_values(
    *,
    bill_number: str,
    vendor_name: str,
    category: str,
    total_amount: int,
    issue_date: str,
    due_date: str,
    description: str,
    notes: str,
) -> dict:
    issued = require_date(issue_date, "Issue date")
    due = require_date(due_date, "Due date")
    require_date_order(issued, due)
    return {
        "bill_number": require_text(bill_number, "Bill number", max_length=40),
        "vendor_name": require_text(vendor_name, "Vendor name"),
        "category": require_choice(category, BILL_CATEGORIES, "Category"),
        "total_amount": require_minor_amount(total_amount),
        "issue_date": issued,
        "due_date": due,
        "description": require_text(description, "Description", required=False, max_length=300),
        "notes": require_text(notes, "Notes", required=False, max_length=500),
    }
