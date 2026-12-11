"""Export every stored table as CSV files inside one ZIP archive.

Amounts stay in paisa, exactly as stored, so the export can be checked against
the database. Nothing is changed.
"""

import csv
import io
import zipfile
from pathlib import Path

from database.connection import connect

EXPORT_TABLES = (
    "business_profile",
    "customers",
    "customer_invoices",
    "customer_payments",
    "bills",
    "bill_payments",
    "financial_transactions",
    "monitoring_alerts",
)


def export_zip(*, db_path: Path | None = None) -> bytes:
    """Return a ZIP with one CSV per table."""
    buffer = io.BytesIO()
    with connect(db_path) as connection, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for table in EXPORT_TABLES:
            cursor = connection.execute(f"SELECT * FROM {table} ORDER BY id")
            text = io.StringIO()
            writer = csv.writer(text)
            writer.writerow([column[0] for column in cursor.description])
            writer.writerows([tuple(row) for row in cursor.fetchall()])
            archive.writestr(f"{table}.csv", text.getvalue())
    return buffer.getvalue()
