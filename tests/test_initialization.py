"""Database creation and connection safety."""

from pathlib import Path
import sqlite3

import pytest

from tests.conftest import TEST_DATABASE_URL

from database.connection import connect
from database.initialization import initialize_database
from database.repositories.customer_repository import add_customer, get_customer

# These checks look at the SQLite file itself. The PostgreSQL run covers the same
# rules through the other test modules.
pytestmark = pytest.mark.skipif(TEST_DATABASE_URL is not None, reason="SQLite-only checks")


def test_initialization_creates_the_database_file(isolate_database: Path) -> None:
    assert isolate_database.exists() is False
    initialize_database(isolate_database)
    assert isolate_database.is_file()


def test_initialization_creates_tables(ready_db: Path) -> None:
    with connect(ready_db) as connection:
        names = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert {
        "business_profile",
        "customers",
        "customer_invoices",
        "bills",
        "financial_transactions",
        "customer_payments",
        "bill_payments",
    } <= names


def test_foreign_keys_are_enabled(ready_db: Path) -> None:
    with connect(ready_db) as connection:
        enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        assert enabled == 1
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO customer_invoices (
                    customer_id, invoice_number, total_amount, issue_date, due_date,
                    created_at, updated_at
                ) VALUES (999, 'INV-MISSING', 100, '2026-01-01', '2026-01-02', 't', 't')
                """
            )


def test_reinitialization_keeps_existing_rows(ready_db: Path) -> None:
    customer = add_customer(name="Hana Iqbal", db_path=ready_db)
    initialize_database(ready_db)
    again = get_customer(customer["id"], db_path=ready_db)
    assert again["name"] == "Hana Iqbal"


def test_failed_transaction_rolls_back(ready_db: Path) -> None:
    with pytest.raises(RuntimeError):
        with connect(ready_db) as connection:
            connection.execute(
                """
                INSERT INTO customers (name, created_at, updated_at)
                VALUES ('Temporary', 't', 't')
                """
            )
            raise RuntimeError("stop before commit")
    with connect(ready_db) as connection:
        count = connection.execute("SELECT COUNT(*) AS total FROM customers").fetchone()["total"]
    assert count == 0


def test_financial_records_cannot_be_deleted(ready_db: Path) -> None:
    customer = add_customer(name="Owen Blake", db_path=ready_db)
    with pytest.raises(sqlite3.IntegrityError):
        with connect(ready_db) as connection:
            connection.execute("DELETE FROM customers WHERE id = ?", (customer["id"],))
    assert get_customer(customer["id"], db_path=ready_db)["name"] == "Owen Blake"
