"""Fictional demo records for presentations and manual testing.

Run once on an empty database:

    python -m database.demo_data

It adds a business profile (if missing), customers, invoices with on-time and
late receipts, bills across every category, and some manual income and
expenses. All dates are relative to today, so overdue and due-soon examples
always exist. Every name is invented. It refuses to run when customers, bills,
or transactions already exist, so it never mixes with real records.
"""

from datetime import date, timedelta
from pathlib import Path

from database.connection import connect
from database.errors import ConflictError
from database.initialization import initialize_database
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile, get_profile
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice
from database.services.financial_service import (
    add_manual_expense,
    add_manual_income,
    record_bill_payment,
    record_customer_payment,
)

PKR = 100  # paisa per rupee

# name, list of (issue offset days, amount PKR, days after due paid or None for open)
_CUSTOMERS = (
    ("Al-Noor Traders", [(-150, 18000, 0), (-110, 22000, 2), (-70, 25000, -3), (-35, 30000, None)]),
    ("Crescent Textiles", [(-160, 40000, 12), (-120, 35000, 20), (-80, 45000, 18), (-50, 38000, None)]),
    ("Saba General Store", [(-90, 6000, 0), (-45, 7500, -1), (-10, 8000, None)]),
    ("Indus Hardware", [(-140, 15000, 25), (-95, 12000, 30), (-20, 9000, None)]),
    ("Margalla Foods", [(-60, 20000, 0), (-5, 14000, None)]),
)


def load_demo_data(*, today: date | None = None, db_path: Path | None = None) -> dict:
    """Insert the demo records and return how many of each were added."""
    current = today or date.today()
    initialize_database(db_path)
    with connect(db_path) as connection:
        used = sum(
            int(connection.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])
            for table in ("customers", "bills", "financial_transactions")
        )
    if used:
        raise ConflictError("Demo data can only be loaded into an empty workspace. Use Temporary reset first.")

    if get_profile(db_path=db_path) is None:
        create_profile(
            business_name="Demo Wholesale Co.",
            owner_name="Demo Owner",
            opening_balance=60000 * PKR,
            db_path=db_path,
        )

    def day(offset: int) -> str:
        return (current + timedelta(days=offset)).isoformat()

    counts = {"customers": 0, "invoices": 0, "receipts": 0, "bills": 0, "transactions": 0}
    number = 1
    for name, invoices in _CUSTOMERS:
        customer = add_customer(name=name, db_path=db_path)
        counts["customers"] += 1
        for issue, amount, paid_after_due in invoices:
            due_offset = issue + 30
            invoice = create_invoice(
                customer_id=customer["id"],
                invoice_number=f"INV-{number:04d}",
                total_amount=amount * PKR,
                issue_date=day(issue),
                due_date=day(due_offset),
                description="Goods supplied",
                db_path=db_path,
            )
            number += 1
            counts["invoices"] += 1
            if paid_after_due is not None and due_offset + paid_after_due <= 0:
                record_customer_payment(
                    invoice_id=invoice["id"],
                    amount=amount * PKR,
                    payment_date=day(due_offset + paid_after_due),
                    db_path=db_path,
                )
                counts["receipts"] += 1

    bills = (
        ("BILL-001", "City Properties", "warehouse_rent", 45000, -40, -10, True),
        ("BILL-002", "LESCO", "electricity", 18500, -25, -6, False),
        ("BILL-003", "SNGPL", "gas", 6200, -12, 2, False),
        ("BILL-004", "WASA", "water", 2400, -10, 5, False),
        ("BILL-005", "Staff payroll", "salaries", 60000, -5, 3, False),
        ("BILL-006", "City Properties", "warehouse_rent", 45000, -2, 20, False),
        ("BILL-007", "FixIt Services", "maintenance", 8000, -3, 12, False),
    )
    for code, vendor, category, amount, issue, due, paid in bills:
        bill = create_bill(
            bill_number=code,
            vendor_name=vendor,
            category=category,
            total_amount=amount * PKR,
            issue_date=day(issue),
            due_date=day(due),
            db_path=db_path,
        )
        counts["bills"] += 1
        if paid:
            record_bill_payment(bill_id=bill["id"], amount=amount * PKR, payment_date=day(due - 1), db_path=db_path)

    for offset, category, amount, text in (
        (-75, "sales", 55000, "Cash sales"),
        (-40, "sales", 48000, "Cash sales"),
        (-8, "services", 12000, "Delivery service"),
        (-2, "sales", 26000, "Cash sales"),
    ):
        add_manual_income(category=category, amount=amount * PKR, transaction_date=day(offset), description=text, db_path=db_path)
        counts["transactions"] += 1
    for offset, category, amount, text in (
        (-60, "transportation", 9000, "Delivery fuel"),
        (-30, "other", 4500, "Stationery"),
        (-6, "transportation", 7000, "Delivery fuel"),
        (-1, "maintenance", 3500, "Shelf repair"),
    ):
        add_manual_expense(category=category, amount=amount * PKR, transaction_date=day(offset), description=text, db_path=db_path)
        counts["transactions"] += 1
    return counts


if __name__ == "__main__":
    added = load_demo_data()
    print("Demo data loaded: " + ", ".join(f"{v} {k}" for k, v in added.items()))
