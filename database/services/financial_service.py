"""Cash totals and the workflows that record a payment together with its transaction."""

from datetime import date
from pathlib import Path

from database.connection import connect
from database.constants import (
    BILL_OVERDUE,
    BILL_PAID,
    BILL_PARTIAL,
    BILL_PENDING,
    INVOICE_OVERDUE,
    INVOICE_PAID,
    INVOICE_PARTIAL,
    INVOICE_UNPAID,
)
from database.errors import ValidationError
from database.repositories import (
    bill_repository,
    business_repository,
    invoice_repository,
    payment_repository,
    transaction_repository,
)
from database.status import bill_status, invoice_status
from database.validation import require_date, require_minor_amount, require_text


def add_manual_income(
    *,
    category: str,
    amount: int,
    transaction_date: str,
    description: str = "",
    payment_method: str = "",
    reference: str = "",
    notes: str = "",
    db_path: Path | None = None,
) -> dict:
    """Record income that is not a customer invoice receipt."""
    return transaction_repository.add_transaction(
        transaction_type="income",
        category=category,
        amount=amount,
        transaction_date=transaction_date,
        description=description,
        payment_method=payment_method,
        reference=reference,
        notes=notes,
        db_path=db_path,
    )


def add_manual_expense(
    *,
    category: str,
    amount: int,
    transaction_date: str,
    description: str = "",
    payment_method: str = "",
    reference: str = "",
    notes: str = "",
    db_path: Path | None = None,
) -> dict:
    """Record an expense that is not a bill payment."""
    return transaction_repository.add_transaction(
        transaction_type="expense",
        category=category,
        amount=amount,
        transaction_date=transaction_date,
        description=description,
        payment_method=payment_method,
        reference=reference,
        notes=notes,
        db_path=db_path,
    )


def record_customer_payment(
    *,
    invoice_id: int,
    amount: int,
    payment_date: str,
    payment_method: str = "cash",
    reference: str = "",
    notes: str = "",
    db_path: Path | None = None,
) -> dict:
    """Record a customer receipt and the matching income transaction together."""
    paid_amount = require_minor_amount(amount)
    paid_on = require_date(payment_date, "Payment date")
    method = _payment_method(payment_method)
    with connect(db_path) as connection:
        invoice = invoice_repository.get_invoice(invoice_id, connection=connection)
        outstanding = invoice_repository.outstanding_amount(invoice_id, connection=connection)
        if paid_amount > outstanding:
            raise ValidationError("Payment exceeds the invoice's outstanding balance.")
        transaction = transaction_repository.add_transaction(
            connection=connection,
            transaction_type="income",
            category="customer_receipt",
            amount=paid_amount,
            transaction_date=paid_on,
            description=f"Receipt for invoice {invoice['invoice_number']}",
            payment_method=method,
            reference=reference,
            notes=notes,
        )
        payment = payment_repository.insert_customer_payment(
            connection,
            invoice_id=invoice_id,
            financial_transaction_id=transaction["id"],
            amount=paid_amount,
            payment_date=paid_on,
            payment_method=method,
            reference=reference,
            notes=notes,
        )
        return {
            "payment": payment,
            "transaction": transaction,
            "outstanding": outstanding - paid_amount,
        }


def record_bill_payment(
    *,
    bill_id: int,
    amount: int,
    payment_date: str,
    payment_method: str = "cash",
    reference: str = "",
    notes: str = "",
    db_path: Path | None = None,
) -> dict:
    """Record a bill payment and the matching expense transaction together."""
    paid_amount = require_minor_amount(amount)
    paid_on = require_date(payment_date, "Payment date")
    method = _payment_method(payment_method)
    with connect(db_path) as connection:
        bill = bill_repository.get_bill(bill_id, connection=connection)
        outstanding = bill_repository.outstanding_amount(bill_id, connection=connection)
        if paid_amount > outstanding:
            raise ValidationError("Payment exceeds the bill's outstanding balance.")
        transaction = transaction_repository.add_transaction(
            connection=connection,
            transaction_type="expense",
            category=bill["category"],
            amount=paid_amount,
            transaction_date=paid_on,
            description=f"Payment for bill {bill['bill_number']}",
            payment_method=method,
            reference=reference,
            notes=notes,
        )
        payment = payment_repository.insert_bill_payment(
            connection,
            bill_id=bill_id,
            financial_transaction_id=transaction["id"],
            amount=paid_amount,
            payment_date=paid_on,
            payment_method=method,
            reference=reference,
            notes=notes,
        )
        return {
            "payment": payment,
            "transaction": transaction,
            "outstanding": outstanding - paid_amount,
        }


def describe_invoice(invoice_id: int, *, as_of: str | None = None, db_path: Path | None = None) -> dict:
    """Return an invoice with its outstanding balance and status."""
    with connect(db_path) as connection:
        invoice = invoice_repository.get_invoice(invoice_id, connection=connection)
        outstanding = invoice_repository.outstanding_amount(invoice_id, connection=connection)
    invoice["outstanding"] = outstanding
    invoice["status"] = invoice_status(
        invoice["total_amount"],
        outstanding,
        invoice["due_date"],
        _as_of(as_of),
    )
    return invoice


def describe_bill(bill_id: int, *, as_of: str | None = None, db_path: Path | None = None) -> dict:
    """Return a bill with its outstanding balance and status."""
    with connect(db_path) as connection:
        bill = bill_repository.get_bill(bill_id, connection=connection)
        outstanding = bill_repository.outstanding_amount(bill_id, connection=connection)
    bill["outstanding"] = outstanding
    bill["status"] = bill_status(bill["total_amount"], outstanding, bill["due_date"], _as_of(as_of))
    return bill


def list_bills_by_status(status: str, *, as_of: str | None = None, db_path: Path | None = None) -> list[dict]:
    """Return bills whose calculated status matches the requested value."""
    requested = _bill_status_name(status)
    today = _as_of(as_of)
    matched: list[dict] = []
    with connect(db_path) as connection:
        for bill in bill_repository.list_bills_on(connection):
            outstanding = bill_repository.outstanding_amount(bill["id"], connection=connection)
            current = bill_status(bill["total_amount"], outstanding, bill["due_date"], today)
            if current == requested:
                bill["outstanding"] = outstanding
                bill["status"] = current
                matched.append(bill)
    return matched


def customer_outstanding(customer_id: int, *, db_path: Path | None = None) -> int:
    """Return the unpaid total for one customer, in paisa."""
    from database.repositories.customer_repository import get_customer

    get_customer(customer_id, db_path=db_path)
    with connect(db_path) as connection:
        invoices = connection.execute(
            "SELECT id FROM customer_invoices WHERE customer_id = ?",
            (customer_id,),
        ).fetchall()
        return sum(
            invoice_repository.outstanding_amount(row["id"], connection=connection)
            for row in invoices
        )


def calculate_available_balance(*, db_path: Path | None = None) -> int:
    """Return opening balance plus income minus expenses, in paisa."""
    summary = calculate_cash_flow_summary(db_path=db_path)
    return summary["available_balance"]


def calculate_total_income(*, db_path: Path | None = None) -> int:
    """Return total income transactions, in paisa."""
    return transaction_repository.sum_by_type("income", db_path=db_path)


def calculate_total_expenses(*, db_path: Path | None = None) -> int:
    """Return total expense transactions, in paisa."""
    return transaction_repository.sum_by_type("expense", db_path=db_path)


def calculate_total_customer_outstanding(*, db_path: Path | None = None) -> int:
    """Return the unpaid amount across every customer invoice, in paisa."""
    with connect(db_path) as connection:
        return _sum_invoice_outstanding(connection)


def calculate_total_bills_outstanding(*, db_path: Path | None = None) -> int:
    """Return the unpaid amount across every bill, in paisa."""
    with connect(db_path) as connection:
        return _sum_bill_outstanding(connection)


def calculate_monthly_income_and_expenses(*, db_path: Path | None = None) -> list[dict]:
    """Return each month's income, expenses, and net cash movement."""
    months = []
    for row in transaction_repository.monthly_totals(db_path=db_path):
        income = int(row["income"])
        expenses = int(row["expenses"])
        months.append(
            {"month": row["month"], "income": income, "expenses": expenses, "net": income - expenses}
        )
    return months


def calculate_cash_flow_summary(*, db_path: Path | None = None) -> dict:
    """Return opening cash, transaction totals, and unpaid obligations.

    Unpaid invoices and unpaid bills are reported separately. They do not
    change available cash.
    """
    with connect(db_path) as connection:
        profile = business_repository.get_profile(connection=connection)
        opening = 0 if profile is None else int(profile["opening_balance"])
        income = transaction_repository.sum_by_type("income", connection=connection)
        expenses = transaction_repository.sum_by_type("expense", connection=connection)
        monthly = []
        for row in transaction_repository.monthly_totals(connection=connection):
            month_income = int(row["income"])
            month_expenses = int(row["expenses"])
            monthly.append(
                {
                    "month": row["month"],
                    "income": month_income,
                    "expenses": month_expenses,
                    "net": month_income - month_expenses,
                }
            )
        return {
            "opening_balance": opening,
            "total_income": income,
            "total_expenses": expenses,
            "net_cash_flow": income - expenses,
            "available_balance": opening + income - expenses,
            "total_customer_outstanding": _sum_invoice_outstanding(connection),
            "total_bills_outstanding": _sum_bill_outstanding(connection),
            "monthly": monthly,
        }


def _sum_invoice_outstanding(connection) -> int:
    invoices = connection.execute("SELECT id FROM customer_invoices").fetchall()
    return sum(invoice_repository.outstanding_amount(row["id"], connection=connection) for row in invoices)


def _sum_bill_outstanding(connection) -> int:
    bills = connection.execute("SELECT id FROM bills").fetchall()
    return sum(bill_repository.outstanding_amount(row["id"], connection=connection) for row in bills)


def _payment_method(value: str) -> str:
    text = require_text(value, "Payment method", required=False, max_length=40)
    return text or "cash"


def _as_of(value: str | None) -> date:
    if value is None:
        return date.today()
    return date.fromisoformat(require_date(value, "As-of date"))


def _bill_status_name(status: str) -> str:
    names = {
        BILL_PENDING.lower(): BILL_PENDING,
        BILL_PARTIAL.lower(): BILL_PARTIAL,
        BILL_PAID.lower(): BILL_PAID,
        BILL_OVERDUE.lower(): BILL_OVERDUE,
    }
    key = require_text(status, "Status", max_length=20).lower()
    if key not in names:
        allowed = ", ".join((BILL_PENDING, BILL_PARTIAL, BILL_PAID, BILL_OVERDUE))
        raise ValidationError(f"Status must be one of: {allowed}.")
    return names[key]


INVOICE_STATUS_NAMES = (INVOICE_UNPAID, INVOICE_PARTIAL, INVOICE_PAID, INVOICE_OVERDUE)
BILL_STATUS_NAMES = (BILL_PENDING, BILL_PARTIAL, BILL_PAID, BILL_OVERDUE)
