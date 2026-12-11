"""Customer invoices. Creating an invoice does not record cash income."""

from pathlib import Path

from database.connection import IntegrityError, connect
from database.errors import ConflictError, NotFoundError
from database.repositories._common import as_dict, rows, translate_integrity_error, utc_now
from database.validation import require_date, require_date_order, require_minor_amount, require_text


def create_invoice(
    *,
    customer_id: int,
    invoice_number: str,
    total_amount: int,
    issue_date: str,
    due_date: str,
    description: str = "",
    notes: str = "",
    db_path: Path | None = None,
    connection=None,
) -> dict:
    """Insert an invoice for an active customer."""
    payload = _invoice_values(
        invoice_number=invoice_number,
        total_amount=total_amount,
        issue_date=issue_date,
        due_date=due_date,
        description=description,
        notes=notes,
    )
    if connection is not None:
        return _insert(connection, customer_id, payload)
    with connect(db_path) as own:
        return _insert(own, customer_id, payload)


def list_invoices(*, db_path: Path | None = None) -> list[dict]:
    """Return every invoice."""
    with connect(db_path) as connection:
        return rows(
            connection.execute(
                "SELECT * FROM customer_invoices ORDER BY issue_date DESC, id DESC"
            )
        )


def get_invoice(invoice_id: int, *, db_path: Path | None = None, connection=None) -> dict:
    """Return one invoice."""
    if connection is not None:
        return _require(connection, invoice_id)
    with connect(db_path) as own:
        return _require(own, invoice_id)


def update_invoice(
    invoice_id: int,
    *,
    description: str | None = None,
    total_amount: int | None = None,
    issue_date: str | None = None,
    due_date: str | None = None,
    notes: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Update an invoice without dropping its total below payments already received."""
    current = get_invoice(invoice_id, db_path=db_path)
    paid = allocated_payments(invoice_id, db_path=db_path)
    new_total = current["total_amount"] if total_amount is None else require_minor_amount(total_amount)
    if new_total < paid:
        raise ConflictError("Invoice total cannot be less than payments already received.")
    payload = _invoice_values(
        invoice_number=current["invoice_number"],
        total_amount=new_total,
        issue_date=current["issue_date"] if issue_date is None else issue_date,
        due_date=current["due_date"] if due_date is None else due_date,
        description=current["description"] if description is None else description,
        notes=current["notes"] if notes is None else notes,
    )
    with connect(db_path) as connection:
        connection.execute(
            """
            UPDATE customer_invoices
            SET description = ?, total_amount = ?, issue_date = ?, due_date = ?,
                notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload["description"],
                payload["total_amount"],
                payload["issue_date"],
                payload["due_date"],
                payload["notes"],
                utc_now(),
                invoice_id,
            ),
        )
    return get_invoice(invoice_id, db_path=db_path)


def delete_invoice(invoice_id: int, *, db_path: Path | None = None) -> dict:
    """Delete an invoice that has no receipts. Paid history stays in place."""
    invoice = get_invoice(invoice_id, db_path=db_path)
    if allocated_payments(invoice_id, db_path=db_path) > 0:
        raise ConflictError(
            "This invoice has payments, so it cannot be deleted. "
            "The receipts and the income transaction they created stay on record."
        )
    with connect(db_path) as connection:
        if allocated_payments(invoice_id, connection=connection) > 0:
            raise ConflictError(
                "This invoice has payments, so it cannot be deleted. "
                "The receipts and the income transaction they created stay on record."
            )
        try:
            connection.execute("DELETE FROM customer_invoices WHERE id = ?", (invoice_id,))
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
    return invoice


def list_customer_invoices(customer_id: int, *, db_path: Path | None = None) -> list[dict]:
    """Return invoices that belong to one customer."""
    from database.repositories.customer_repository import get_customer

    get_customer(customer_id, db_path=db_path)
    with connect(db_path) as connection:
        return rows(
            connection.execute(
                """
                SELECT * FROM customer_invoices
                WHERE customer_id = ?
                ORDER BY issue_date DESC, id DESC
                """,
                (customer_id,),
            )
        )


def outstanding_amount(invoice_id: int, *, db_path: Path | None = None, connection=None) -> int:
    """Return the unpaid portion of an invoice, in paisa."""
    if connection is not None:
        return _outstanding(connection, invoice_id)
    with connect(db_path) as own:
        return _outstanding(own, invoice_id)


def allocated_payments(invoice_id: int, *, db_path: Path | None = None, connection=None) -> int:
    """Return the sum of payments allocated to an invoice."""
    if connection is not None:
        invoice = _require(connection, invoice_id)
        return invoice["total_amount"] - _outstanding(connection, invoice_id)
    with connect(db_path) as own:
        invoice = _require(own, invoice_id)
        return invoice["total_amount"] - _outstanding(own, invoice_id)


def _insert(connection, customer_id: int, payload: dict) -> dict:
    from database.repositories.customer_repository import get_customer

    customer = get_customer(customer_id, connection=connection)
    if customer["is_active"] != 1:
        raise ConflictError("Archived customers cannot receive new invoices.")
    now = utc_now()
    try:
        cursor = connection.execute(
            """
            INSERT INTO customer_invoices (
                customer_id, invoice_number, description, total_amount,
                issue_date, due_date, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                payload["invoice_number"],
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
    return _require(connection, cursor.lastrowid)


def _outstanding(connection, invoice_id: int) -> int:
    invoice = _require(connection, invoice_id)
    paid = connection.execute(
        "SELECT COALESCE(SUM(amount), 0) AS paid FROM customer_payments WHERE invoice_id = ?",
        (invoice_id,),
    ).fetchone()["paid"]
    return int(invoice["total_amount"]) - int(paid)


def _require(connection, invoice_id: int) -> dict:
    row = connection.execute(
        "SELECT * FROM customer_invoices WHERE id = ?",
        (invoice_id,),
    ).fetchone()
    found = as_dict(row)
    if found is None:
        raise NotFoundError("Invoice not found.")
    return found


def _invoice_values(
    *,
    invoice_number: str,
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
        "invoice_number": require_text(invoice_number, "Invoice number", max_length=40),
        "total_amount": require_minor_amount(total_amount),
        "issue_date": issued,
        "due_date": due,
        "description": require_text(description, "Description", required=False, max_length=300),
        "notes": require_text(notes, "Notes", required=False, max_length=500),
    }
