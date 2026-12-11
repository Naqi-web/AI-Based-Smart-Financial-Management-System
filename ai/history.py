"""Invoice payment history shared by risk detection, prediction, and the assistant.

Every figure here is read from stored invoices and receipts. Nothing is written.

An invoice is *settled* when its outstanding balance is zero. Its settled date is
the date of the receipt that cleared it. Delay is the number of days between the
due date and the settled date (zero when it was paid on or before the due date).
An invoice that is still open and already past its due date counts its delay up
to the as-of date.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from database.connection import connect
from database.repositories import invoice_repository, payment_repository


@dataclass(frozen=True)
class InvoiceHistory:
    """One invoice with the timing facts the AI modules need."""

    invoice_id: int
    invoice_number: str
    customer_id: int
    customer_name: str
    customer_active: bool
    customer_since: date
    total_amount: int
    outstanding: int
    issue_date: date
    due_date: date
    settled_date: date | None

    @property
    def is_open(self) -> bool:
        return self.outstanding > 0

    def delay_days(self, as_of: date) -> int:
        """Days past the due date: until settlement, or until ``as_of`` while open."""
        end = self.settled_date if self.settled_date is not None else as_of
        return max(0, (end - self.due_date).days)

    def was_late(self) -> bool:
        """True for a settled invoice that was paid after its due date."""
        return self.settled_date is not None and self.settled_date > self.due_date


def load_invoice_history(*, as_of: date, db_path: Path | None = None) -> list[InvoiceHistory]:
    """Return every invoice issued on or before ``as_of``, oldest first."""
    records: list[InvoiceHistory] = []
    with connect(db_path) as connection:
        customers = {
            int(row["id"]): dict(row)
            for row in connection.execute("SELECT * FROM customers").fetchall()
        }
        invoices = connection.execute(
            "SELECT * FROM customer_invoices WHERE issue_date <= ? ORDER BY issue_date, id",
            (as_of.isoformat(),),
        ).fetchall()
        for invoice in invoices:
            invoice_id = int(invoice["id"])
            outstanding = invoice_repository.outstanding_amount(invoice_id, connection=connection)
            settled = None
            if outstanding <= 0:
                payments = payment_repository.list_customer_payments(invoice_id, connection=connection)
                if payments:
                    settled = date.fromisoformat(max(p["payment_date"] for p in payments))
            customer = customers[int(invoice["customer_id"])]
            first_issue = connection.execute(
                "SELECT MIN(issue_date) AS first FROM customer_invoices WHERE customer_id = ?",
                (customer["id"],),
            ).fetchone()["first"]
            since = min(date.fromisoformat(first_issue), date.fromisoformat(customer["created_at"][:10]))
            records.append(
                InvoiceHistory(
                    invoice_id=invoice_id,
                    invoice_number=invoice["invoice_number"],
                    customer_id=int(customer["id"]),
                    customer_name=customer["name"],
                    customer_active=int(customer["is_active"]) == 1,
                    customer_since=since,
                    total_amount=int(invoice["total_amount"]),
                    outstanding=outstanding,
                    issue_date=date.fromisoformat(invoice["issue_date"]),
                    due_date=date.fromisoformat(invoice["due_date"]),
                    settled_date=settled,
                )
            )
    return records


def earlier_invoices(history: list[InvoiceHistory], current: InvoiceHistory) -> list[InvoiceHistory]:
    """Settled invoices of the same customer that were settled before ``current`` was issued.

    Only these are known at the time the current invoice is issued, so only these
    may be used as inputs. This keeps the outcome being predicted out of the features.
    """
    return [
        item
        for item in history
        if item.customer_id == current.customer_id
        and item.invoice_id != current.invoice_id
        and item.settled_date is not None
        and item.settled_date <= current.issue_date
    ]
