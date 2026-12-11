"""Cash movements. Amounts are positive paisa; the type says which way the cash moved."""

from pathlib import Path

from database.connection import IntegrityError, connect
from database.constants import TRANSACTION_TYPES
from database.errors import ConflictError, NotFoundError
from database.repositories._common import as_dict, rows, translate_integrity_error, utc_now
from database.validation import (
    like_contains,
    require_choice,
    require_date,
    require_minor_amount,
    require_text,
)


def add_transaction(
    *,
    transaction_type: str,
    category: str,
    amount: int,
    transaction_date: str,
    description: str = "",
    payment_method: str = "",
    reference: str = "",
    notes: str = "",
    db_path: Path | None = None,
    connection=None,
) -> dict:
    """Insert one income or expense transaction."""
    payload = _transaction_values(
        transaction_type=transaction_type,
        category=category,
        amount=amount,
        transaction_date=transaction_date,
        description=description,
        payment_method=payment_method,
        reference=reference,
        notes=notes,
    )
    if connection is not None:
        return _insert(connection, payload)
    with connect(db_path) as own:
        return _insert(own, payload)


def get_transaction(transaction_id: int, *, db_path: Path | None = None, connection=None) -> dict:
    """Return one transaction."""
    if connection is not None:
        return _require(connection, transaction_id)
    with connect(db_path) as own:
        return _require(own, transaction_id)


LINKED_TRANSACTION_MESSAGE = (
    "This transaction belongs to a customer receipt or bill payment, so it cannot be edited. "
    "Correction and reversal are not available yet."
)
LINKED_TRANSACTION_DELETE_MESSAGE = (
    "This transaction belongs to a customer receipt or bill payment, so it cannot be deleted. "
    "Correction and reversal are not available yet."
)


def payment_link(transaction_id: int, *, db_path: Path | None = None, connection=None) -> str | None:
    """Return customer_payment, bill_payment, or None for a manual transaction."""
    if connection is not None:
        return _payment_link(connection, transaction_id)
    with connect(db_path) as own:
        return _payment_link(own, transaction_id)


def update_transaction(
    transaction_id: int,
    *,
    transaction_type: str | None = None,
    category: str | None = None,
    amount: int | None = None,
    transaction_date: str | None = None,
    description: str | None = None,
    payment_method: str | None = None,
    reference: str | None = None,
    notes: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Update a manual transaction. Linked payment transactions stay unchanged."""
    current = get_transaction(transaction_id, db_path=db_path)
    if payment_link(transaction_id, db_path=db_path) is not None:
        raise ConflictError(LINKED_TRANSACTION_MESSAGE)
    payload = _transaction_values(
        transaction_type=current["transaction_type"] if transaction_type is None else transaction_type,
        category=current["category"] if category is None else category,
        amount=current["amount"] if amount is None else amount,
        transaction_date=current["transaction_date"] if transaction_date is None else transaction_date,
        description=current["description"] if description is None else description,
        payment_method=current["payment_method"] if payment_method is None else payment_method,
        reference=current["reference"] if reference is None else reference,
        notes=current["notes"] if notes is None else notes,
    )
    with connect(db_path) as connection:
        if _payment_link(connection, transaction_id) is not None:
            raise ConflictError(LINKED_TRANSACTION_MESSAGE)
        connection.execute(
            """
            UPDATE financial_transactions
            SET transaction_type = ?, category = ?, description = ?, amount = ?,
                transaction_date = ?, payment_method = ?, reference = ?, notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                payload["transaction_type"],
                payload["category"],
                payload["description"],
                payload["amount"],
                payload["transaction_date"],
                payload["payment_method"],
                payload["reference"],
                payload["notes"],
                utc_now(),
                transaction_id,
            ),
        )
    return get_transaction(transaction_id, db_path=db_path)


def delete_transaction(transaction_id: int, *, db_path: Path | None = None) -> dict:
    """Delete a manual transaction. Payment transactions stay linked to their receipt or bill."""
    current = get_transaction(transaction_id, db_path=db_path)
    if payment_link(transaction_id, db_path=db_path) is not None:
        raise ConflictError(LINKED_TRANSACTION_DELETE_MESSAGE)
    with connect(db_path) as connection:
        if _payment_link(connection, transaction_id) is not None:
            raise ConflictError(LINKED_TRANSACTION_DELETE_MESSAGE)
        try:
            connection.execute("DELETE FROM financial_transactions WHERE id = ?", (transaction_id,))
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
    return current


def list_transactions(
    *,
    transaction_type: str | None = None,
    category: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    query: str | None = None,
    db_path: Path | None = None,
    connection=None,
) -> list[dict]:
    """Return transactions, optionally filtered by type, category, date, or text."""
    if connection is not None:
        return _list(
            connection,
            transaction_type=transaction_type,
            category=category,
            start_date=start_date,
            end_date=end_date,
            query=query,
        )
    with connect(db_path) as own:
        return _list(
            own,
            transaction_type=transaction_type,
            category=category,
            start_date=start_date,
            end_date=end_date,
            query=query,
        )


def sum_by_type(transaction_type: str, *, db_path: Path | None = None, connection=None) -> int:
    """Return the total paisa recorded for income or expense."""
    kind = require_choice(transaction_type, TRANSACTION_TYPES, "Transaction type")
    sql = "SELECT COALESCE(SUM(amount), 0) AS total FROM financial_transactions WHERE transaction_type = ?"
    if connection is not None:
        return int(connection.execute(sql, (kind,)).fetchone()["total"])
    with connect(db_path) as own:
        return int(own.execute(sql, (kind,)).fetchone()["total"])


def monthly_totals(*, db_path: Path | None = None, connection=None) -> list[dict]:
    """Return income and expense totals grouped by calendar month."""
    sql = """
        SELECT substr(transaction_date, 1, 7) AS month,
               COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS income,
               COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS expenses
        FROM financial_transactions
        GROUP BY month
        ORDER BY month
    """
    if connection is not None:
        return rows(connection.execute(sql))
    with connect(db_path) as own:
        return rows(own.execute(sql))


def _insert(connection, payload: dict) -> dict:
    now = utc_now()
    cursor = connection.execute(
        """
        INSERT INTO financial_transactions (
            transaction_type, category, description, amount, transaction_date,
            payment_method, reference, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload["transaction_type"],
            payload["category"],
            payload["description"],
            payload["amount"],
            payload["transaction_date"],
            payload["payment_method"],
            payload["reference"],
            payload["notes"],
            now,
            now,
        ),
    )
    return _require(connection, cursor.lastrowid)


def _list(
    connection,
    *,
    transaction_type: str | None,
    category: str | None,
    start_date: str | None,
    end_date: str | None,
    query: str | None,
) -> list[dict]:
    clauses: list[str] = []
    params: list[str] = []
    if transaction_type:
        clauses.append("transaction_type = ?")
        params.append(require_choice(transaction_type, TRANSACTION_TYPES, "Transaction type"))
    if category:
        clauses.append("category = ?")
        params.append(require_text(category, "Category", max_length=40))
    if start_date:
        clauses.append("transaction_date >= ?")
        params.append(require_date(start_date, "Start date"))
    if end_date:
        clauses.append("transaction_date <= ?")
        params.append(require_date(end_date, "End date"))
    if query and query.strip():
        pattern = like_contains(query.strip())
        clauses.append(
            "(description LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\' "
            "OR reference LIKE ? ESCAPE '\\' OR notes LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern, pattern])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT * FROM financial_transactions
        {where}
        ORDER BY transaction_date DESC, id DESC
    """
    return rows(connection.execute(sql, params))


def _payment_link(connection, transaction_id: int) -> str | None:
    _require(connection, transaction_id)
    customer_payment = connection.execute(
        "SELECT id FROM customer_payments WHERE financial_transaction_id = ?",
        (transaction_id,),
    ).fetchone()
    if customer_payment is not None:
        return "customer_payment"
    bill_payment = connection.execute(
        "SELECT id FROM bill_payments WHERE financial_transaction_id = ?",
        (transaction_id,),
    ).fetchone()
    if bill_payment is not None:
        return "bill_payment"
    return None


def _require(connection, transaction_id: int) -> dict:
    row = connection.execute(
        "SELECT * FROM financial_transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    found = as_dict(row)
    if found is None:
        raise NotFoundError("Transaction not found.")
    return found


def _transaction_values(
    *,
    transaction_type: str,
    category: str,
    amount: int,
    transaction_date: str,
    description: str,
    payment_method: str,
    reference: str,
    notes: str,
) -> dict:
    return {
        "transaction_type": require_choice(transaction_type, TRANSACTION_TYPES, "Transaction type"),
        "category": require_text(category, "Category", max_length=40),
        "amount": require_minor_amount(amount),
        "transaction_date": require_date(transaction_date, "Transaction date"),
        "description": require_text(description, "Description", required=False, max_length=300),
        "payment_method": require_text(payment_method, "Payment method", required=False, max_length=40),
        "reference": require_text(reference, "Reference", required=False, max_length=80),
        "notes": require_text(notes, "Notes", required=False, max_length=500),
    }
