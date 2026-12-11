"""Clear stored financial activity without removing the schema or business profile.

This module is not called during application startup.
"""

from pathlib import Path

from database.connection import connect, trigger_names
from database.errors import DatabaseError

_FINANCIAL_TABLES = (
    "customer_payments",
    "bill_payments",
    "customer_invoices",
    "bills",
    "financial_transactions",
    "customers",
)

_PRESERVED_TRIGGERS = (
    "prevent_customer_delete",
    "prevent_invoice_delete",
    "prevent_bill_delete",
    "prevent_transaction_delete",
    "prevent_customer_payment_delete",
    "prevent_bill_payment_delete",
    "customer_payment_rules",
    "bill_payment_rules",
)


def clear_financial_data(*, db_path: Path | None = None) -> dict:
    """Remove financial rows in one transaction. The business profile stays."""
    try:
        with connect(db_path) as connection:
            _open_reset(connection)
            _delete_financial_rows(connection)
            _close_reset(connection)
            remaining = {
                table: int(connection.execute(f"SELECT COUNT(*) AS total FROM {table}").fetchone()["total"])
                for table in _FINANCIAL_TABLES
            }
            profile_count = int(
                connection.execute("SELECT COUNT(*) AS total FROM business_profile").fetchone()["total"]
            )
            triggers = trigger_names(connection)
            if remaining != {table: 0 for table in _FINANCIAL_TABLES}:
                raise DatabaseError("Financial data could not be cleared. Nothing was removed.")
            if not set(_PRESERVED_TRIGGERS) <= triggers:
                raise DatabaseError("Financial data could not be cleared. Nothing was removed.")
            return {"removed": True, "business_profiles": profile_count}
    except DatabaseError:
        raise
    except Exception as exc:
        raise DatabaseError("Financial data could not be cleared. Nothing was removed.") from exc


def _open_reset(connection) -> None:
    connection.execute(
        """
        INSERT INTO maintenance_state (id, allow_reset) VALUES (1, 1)
        ON CONFLICT(id) DO UPDATE SET allow_reset = 1
        """
    )


def _close_reset(connection) -> None:
    connection.execute("UPDATE maintenance_state SET allow_reset = 0 WHERE id = 1")
    flag = connection.execute(
        "SELECT allow_reset FROM maintenance_state WHERE id = 1"
    ).fetchone()["allow_reset"]
    if int(flag) != 0:
        raise DatabaseError("Financial data could not be cleared. Nothing was removed.")


def _delete_financial_rows(connection) -> None:
    """Delete dependents before the records they reference."""
    for table in _FINANCIAL_TABLES:
        connection.execute(f"DELETE FROM {table}")
