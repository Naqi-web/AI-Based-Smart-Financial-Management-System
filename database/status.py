"""Derived invoice and bill statuses.

Paid takes precedence. A remaining balance past the due date is Overdue,
including a balance that has already been partly paid.
"""

from datetime import date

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


def invoice_status(total_amount: int, outstanding: int, due_date: str, as_of: date) -> str:
    """Return Unpaid, Partial, Paid, or Overdue."""
    return _status(
        total_amount,
        outstanding,
        due_date,
        as_of,
        unpaid_label=INVOICE_UNPAID,
        partial_label=INVOICE_PARTIAL,
        paid_label=INVOICE_PAID,
        overdue_label=INVOICE_OVERDUE,
    )


def bill_status(total_amount: int, outstanding: int, due_date: str, as_of: date) -> str:
    """Return Pending, Partial, Paid, or Overdue."""
    return _status(
        total_amount,
        outstanding,
        due_date,
        as_of,
        unpaid_label=BILL_PENDING,
        partial_label=BILL_PARTIAL,
        paid_label=BILL_PAID,
        overdue_label=BILL_OVERDUE,
    )


def _status(
    total_amount: int,
    outstanding: int,
    due_date: str,
    as_of: date,
    *,
    unpaid_label: str,
    partial_label: str,
    paid_label: str,
    overdue_label: str,
) -> str:
    if outstanding <= 0:
        return paid_label
    if date.fromisoformat(due_date) < as_of:
        return overdue_label
    if outstanding < total_amount:
        return partial_label
    return unpaid_label
