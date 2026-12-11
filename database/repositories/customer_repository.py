"""Customer records. Customers are archived rather than deleted."""

from pathlib import Path

from database.connection import IntegrityError, connect
from database.errors import ConflictError, NotFoundError
from database.repositories._common import as_dict, rows, translate_integrity_error, utc_now
from database.validation import like_contains, require_email, require_text


def add_customer(
    *,
    name: str,
    phone: str = "",
    email: str = "",
    address: str = "",
    notes: str = "",
    db_path: Path | None = None,
) -> dict:
    """Insert a customer."""
    payload = _customer_values(name=name, phone=phone, email=email, address=address, notes=notes)
    now = utc_now()
    with connect(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO customers (name, phone, email, address, notes, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (payload["name"], payload["phone"], payload["email"], payload["address"], payload["notes"], now, now),
        )
        customer_id = cursor.lastrowid
    return get_customer(customer_id, db_path=db_path)


def list_customers(*, active_only: bool = False, db_path: Path | None = None) -> list[dict]:
    """Return customers, optionally hiding archived records."""
    sql = "SELECT * FROM customers"
    params: tuple = ()
    if active_only:
        sql += " WHERE is_active = 1"
    sql += " ORDER BY name, id"
    with connect(db_path) as connection:
        return rows(connection.execute(sql, params))


def get_customer(customer_id: int, *, db_path: Path | None = None, connection=None) -> dict:
    """Return one customer."""
    if connection is not None:
        return _require(connection, customer_id)
    with connect(db_path) as own:
        return _require(own, customer_id)


def update_customer(
    customer_id: int,
    *,
    name: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    address: str | None = None,
    notes: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Update customer details. This does not change financial history."""
    current = get_customer(customer_id, db_path=db_path)
    payload = _customer_values(
        name=current["name"] if name is None else name,
        phone=current["phone"] if phone is None else phone,
        email=current["email"] if email is None else email,
        address=current["address"] if address is None else address,
        notes=current["notes"] if notes is None else notes,
    )
    with connect(db_path) as connection:
        connection.execute(
            """
            UPDATE customers
            SET name = ?, phone = ?, email = ?, address = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload["name"],
                payload["phone"],
                payload["email"],
                payload["address"],
                payload["notes"],
                utc_now(),
                customer_id,
            ),
        )
    return get_customer(customer_id, db_path=db_path)


def search_customers(query: str, *, db_path: Path | None = None) -> list[dict]:
    """Find customers by name, phone, or email."""
    text = query.strip()
    if not text:
        return list_customers(db_path=db_path)
    pattern = like_contains(text)
    with connect(db_path) as connection:
        return rows(
            connection.execute(
                """
                SELECT * FROM customers
                WHERE name LIKE ? ESCAPE '\\'
                   OR phone LIKE ? ESCAPE '\\'
                   OR email LIKE ? ESCAPE '\\'
                ORDER BY name, id
                """,
                (pattern, pattern, pattern),
            )
        )


def delete_customer(customer_id: int, *, db_path: Path | None = None) -> None:
    """Refuse permanent deletion. The database keeps every customer row."""
    get_customer(customer_id, db_path=db_path)
    with connect(db_path) as connection:
        invoice_count = connection.execute(
            "SELECT COUNT(*) AS total FROM customer_invoices WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()["total"]
        if invoice_count:
            raise ConflictError(
                "This customer has invoices, so they can only be archived. "
                "Invoices and payments stay on record."
            )
        try:
            connection.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc


def archive_customer(customer_id: int, *, db_path: Path | None = None) -> dict:
    """Mark a customer inactive without removing financial records."""
    get_customer(customer_id, db_path=db_path)
    with connect(db_path) as connection:
        try:
            connection.execute(
                "UPDATE customers SET is_active = 0, updated_at = ? WHERE id = ?",
                (utc_now(), customer_id),
            )
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
    return get_customer(customer_id, db_path=db_path)


def _require(connection, customer_id: int) -> dict:
    row = connection.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    found = as_dict(row)
    if found is None:
        raise NotFoundError("Customer not found.")
    return found


def _customer_values(*, name: str, phone: str, email: str, address: str, notes: str) -> dict:
    return {
        "name": require_text(name, "Customer name"),
        "phone": require_text(phone, "Phone", required=False, max_length=40),
        "email": require_email(email),
        "address": require_text(address, "Address", required=False, max_length=300),
        "notes": require_text(notes, "Notes", required=False, max_length=500),
    }
