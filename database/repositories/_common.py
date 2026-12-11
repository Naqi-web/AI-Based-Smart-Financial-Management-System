"""Small helpers used by repositories."""

from datetime import datetime, timezone

from database.errors import ConflictError


def utc_now() -> str:
    """Return a UTC timestamp without microseconds."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def as_dict(row) -> dict | None:
    """Convert a database row into a plain dictionary."""
    if row is None:
        return None
    return dict(row)


def rows(result) -> list[dict]:
    """Convert a cursor result into dictionaries."""
    return [dict(row) for row in result.fetchall()]


def translate_integrity_error(exc: Exception) -> ConflictError:
    """Turn a SQLite integrity failure into a domain error."""
    message = str(exc).lower()
    if "invoice_number" in message:
        return ConflictError("An invoice with this number already exists.")
    if "bill_number" in message:
        return ConflictError("A bill with this number already exists.")
    if "customers cannot be deleted" in message:
        return ConflictError("Customers cannot be deleted. Archive the customer instead.")
    if "invoices with payments cannot be deleted" in message:
        return ConflictError(
            "This invoice has payments, so it cannot be deleted. "
            "The receipts and the income transaction they created stay on record."
        )
    if "bills with payments cannot be deleted" in message:
        return ConflictError(
            "This bill has payments, so it cannot be deleted. "
            "The payments and the expense transaction they created stay on record."
        )
    if "linked financial transactions cannot be deleted" in message:
        return ConflictError(
            "This transaction belongs to a customer receipt or bill payment, so it cannot be deleted. "
            "Correction and reversal are not available yet."
        )
    if "financial records cannot be deleted" in message:
        return ConflictError(
            "Payments cannot be deleted. A receipt or bill payment is stored together with its cash transaction, "
            "and reversal is not available yet."
        )
    if "payment exceeds" in message:
        return ConflictError("The payment is larger than the remaining balance.")
    if "already linked" in message:
        return ConflictError("That financial transaction is already linked to a payment.")
    if "requires an income" in message or "requires an expense" in message:
        return ConflictError("The financial transaction type does not match this payment.")
    if "foreign key" in message:
        return ConflictError("The related record does not exist.")
    return ConflictError("The database rejected this change.")
