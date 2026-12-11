"""Payment rows. These functions must run inside an existing transaction."""

from database.connection import IntegrityError
from database.errors import ConflictError, NotFoundError
from database.repositories._common import as_dict, rows, translate_integrity_error, utc_now
from database.validation import require_date, require_minor_amount, require_text


def insert_customer_payment(
    connection,
    *,
    invoice_id: int,
    financial_transaction_id: int,
    amount: int,
    payment_date: str,
    payment_method: str,
    reference: str,
    notes: str,
) -> dict:
    """Insert a customer payment linked to one income transaction."""
    paid_on = require_date(payment_date, "Payment date")
    try:
        cursor = connection.execute(
            """
            INSERT INTO customer_payments (
                invoice_id, financial_transaction_id, amount, payment_date,
                payment_method, reference, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice_id,
                financial_transaction_id,
                require_minor_amount(amount),
                paid_on,
                require_text(payment_method, "Payment method", required=False, max_length=40),
                require_text(reference, "Reference", required=False, max_length=80),
                require_text(notes, "Notes", required=False, max_length=500),
                utc_now(),
            ),
        )
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from exc
    return _require_customer_payment(connection, cursor.lastrowid)


def insert_bill_payment(
    connection,
    *,
    bill_id: int,
    financial_transaction_id: int,
    amount: int,
    payment_date: str,
    payment_method: str,
    reference: str,
    notes: str,
) -> dict:
    """Insert a bill payment linked to one expense transaction."""
    paid_on = require_date(payment_date, "Payment date")
    try:
        cursor = connection.execute(
            """
            INSERT INTO bill_payments (
                bill_id, financial_transaction_id, amount, payment_date,
                payment_method, reference, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bill_id,
                financial_transaction_id,
                require_minor_amount(amount),
                paid_on,
                require_text(payment_method, "Payment method", required=False, max_length=40),
                require_text(reference, "Reference", required=False, max_length=80),
                require_text(notes, "Notes", required=False, max_length=500),
                utc_now(),
            ),
        )
    except IntegrityError as exc:
        raise translate_integrity_error(exc) from exc
    return _require_bill_payment(connection, cursor.lastrowid)


def list_customer_payments(invoice_id: int, *, db_path=None, connection=None) -> list[dict]:
    """Return payments allocated to one invoice."""
    sql = """
        SELECT * FROM customer_payments
        WHERE invoice_id = ?
        ORDER BY payment_date, id
    """
    if connection is not None:
        return rows(connection.execute(sql, (invoice_id,)))
    from database.connection import connect

    with connect(db_path) as own:
        return rows(own.execute(sql, (invoice_id,)))


def list_bill_payments(bill_id: int, *, db_path=None, connection=None) -> list[dict]:
    """Return payments made against one bill."""
    sql = "SELECT * FROM bill_payments WHERE bill_id = ? ORDER BY payment_date, id"
    if connection is not None:
        return rows(connection.execute(sql, (bill_id,)))
    from database.connection import connect

    with connect(db_path) as own:
        return rows(own.execute(sql, (bill_id,)))


PAYMENT_DELETE_BLOCKED = (
    "Payments cannot be deleted. A receipt or bill payment is stored together with its cash transaction, "
    "and reversal is not available yet."
)


def delete_customer_payment(payment_id: int, *, db_path=None) -> None:
    """Refuse to remove a receipt. The database trigger blocks the delete."""
    from database.connection import connect

    with connect(db_path) as connection:
        _require_customer_payment(connection, payment_id)
        try:
            connection.execute("DELETE FROM customer_payments WHERE id = ?", (payment_id,))
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
        raise ConflictError(PAYMENT_DELETE_BLOCKED)


def delete_bill_payment(payment_id: int, *, db_path=None) -> None:
    """Refuse to remove a bill payment. The database trigger blocks the delete."""
    from database.connection import connect

    with connect(db_path) as connection:
        _require_bill_payment(connection, payment_id)
        try:
            connection.execute("DELETE FROM bill_payments WHERE id = ?", (payment_id,))
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
        raise ConflictError(PAYMENT_DELETE_BLOCKED)


def list_payment_history(*, db_path=None) -> dict:
    """Return customer receipts and bill payments, newest first."""
    from database.connection import connect

    with connect(db_path) as connection:
        customer_rows = rows(
            connection.execute(
                """
                SELECT customer_payments.*, customer_invoices.invoice_number, customers.name AS customer_name
                FROM customer_payments
                JOIN customer_invoices ON customer_invoices.id = customer_payments.invoice_id
                JOIN customers ON customers.id = customer_invoices.customer_id
                ORDER BY customer_payments.payment_date DESC, customer_payments.id DESC
                """
            )
        )
        bill_rows = rows(
            connection.execute(
                """
                SELECT bill_payments.*, bills.bill_number, bills.vendor_name
                FROM bill_payments
                JOIN bills ON bills.id = bill_payments.bill_id
                ORDER BY bill_payments.payment_date DESC, bill_payments.id DESC
                """
            )
        )
    return {"customer_payments": customer_rows, "bill_payments": bill_rows}


def _require_customer_payment(connection, payment_id: int) -> dict:
    row = connection.execute(
        "SELECT * FROM customer_payments WHERE id = ?",
        (payment_id,),
    ).fetchone()
    found = as_dict(row)
    if found is None:
        raise NotFoundError("Customer payment not found.")
    return found


def _require_bill_payment(connection, payment_id: int) -> dict:
    row = connection.execute("SELECT * FROM bill_payments WHERE id = ?", (payment_id,)).fetchone()
    found = as_dict(row)
    if found is None:
        raise NotFoundError("Bill payment not found.")
    return found
