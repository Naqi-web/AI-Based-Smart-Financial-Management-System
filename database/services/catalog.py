"""Read models for the financial pages.

Outstanding balances and statuses are calculated here. Pages display these
results and do not keep a second copy of the figures.
"""

from datetime import date
from pathlib import Path

from database.constants import BILL_OVERDUE, BILL_PAID
from database.repositories.bill_repository import list_bills
from database.repositories.business_repository import get_profile
from database.repositories.customer_repository import get_customer, list_customers, search_customers
from database.repositories.invoice_repository import list_customer_invoices, list_invoices, outstanding_amount
from database.repositories.payment_repository import list_bill_payments, list_customer_payments, list_payment_history
from database.repositories.transaction_repository import list_transactions, payment_link
from database.services.financial_service import (
    calculate_cash_flow_summary,
    customer_outstanding,
    describe_bill,
    describe_invoice,
)


def list_customer_views(
    *,
    query: str = "",
    include_archived: bool = False,
    db_path: Path | None = None,
) -> list[dict]:
    """Return customers with outstanding balances for the customers page."""
    if query.strip():
        customers = search_customers(query, db_path=db_path)
    else:
        customers = list_customers(active_only=not include_archived, db_path=db_path)
    if query.strip() and not include_archived:
        customers = [customer for customer in customers if customer["is_active"] == 1]

    views = []
    for customer in customers:
        outstanding = customer_outstanding(customer["id"], db_path=db_path)
        invoices = list_customer_invoices(customer["id"], db_path=db_path)
        unpaid = sum(
            1
            for invoice in invoices
            if outstanding_amount(invoice["id"], db_path=db_path) > 0
        )
        if customer["is_active"] != 1:
            display_status = "Archived"
        elif outstanding > 0:
            display_status = "Outstanding"
        else:
            display_status = "Clear"
        views.append(
            {
                **customer,
                "outstanding": outstanding,
                "invoice_count": len(invoices),
                "unpaid_invoices": unpaid,
                "display_status": display_status,
            }
        )
    return views


def customer_detail(customer_id: int, *, as_of: str | None = None, db_path: Path | None = None) -> dict:
    """Return one customer's contact details, invoices, and receipts."""
    customer = get_customer(customer_id, db_path=db_path)
    invoices = []
    total_invoiced = 0
    total_paid = 0
    unpaid_invoices = 0
    payments = []
    for invoice in list_customer_invoices(customer_id, db_path=db_path):
        described = describe_invoice(invoice["id"], as_of=as_of, db_path=db_path)
        paid = described["total_amount"] - described["outstanding"]
        described["customer_name"] = customer["name"]
        described["paid"] = paid
        described["payments"] = list_customer_payments(invoice["id"], db_path=db_path)
        total_invoiced += described["total_amount"]
        total_paid += paid
        if described["outstanding"] > 0:
            unpaid_invoices += 1
        for payment in described["payments"]:
            receipt = dict(payment)
            receipt["invoice_number"] = described["invoice_number"]
            payments.append(receipt)
        invoices.append(described)
    payments.sort(key=lambda item: (item["payment_date"], item["id"]), reverse=True)
    return {
        "customer": customer,
        "total_invoiced": total_invoiced,
        "total_paid": total_paid,
        "outstanding": customer_outstanding(customer_id, db_path=db_path),
        "unpaid_invoices": unpaid_invoices,
        "invoices": invoices,
        "payments": payments,
    }


def list_invoice_views(
    *,
    query: str = "",
    status: str = "",
    customer_id: int | None = None,
    as_of: str | None = None,
    db_path: Path | None = None,
) -> list[dict]:
    """Return invoices with customer names, payments, and calculated status."""
    names = {customer["id"]: customer["name"] for customer in list_customers(db_path=db_path)}
    needle = query.strip().lower()
    views = []
    for invoice in list_invoices(db_path=db_path):
        if customer_id is not None and invoice["customer_id"] != customer_id:
            continue
        described = describe_invoice(invoice["id"], as_of=as_of, db_path=db_path)
        if status and described["status"] != status:
            continue
        customer_name = names.get(described["customer_id"], "")
        haystack = " ".join(
            (
                described["invoice_number"],
                described["description"],
                described["notes"],
                customer_name,
            )
        ).lower()
        if needle and needle not in haystack:
            continue
        described["customer_name"] = customer_name
        described["paid"] = described["total_amount"] - described["outstanding"]
        views.append(described)
    return views


def invoice_detail(invoice_id: int, *, as_of: str | None = None, db_path: Path | None = None) -> dict:
    """Return one invoice, its customer, and the payments allocated to it."""
    described = describe_invoice(invoice_id, as_of=as_of, db_path=db_path)
    customer = get_customer(described["customer_id"], db_path=db_path)
    described["customer_name"] = customer["name"]
    described["paid"] = described["total_amount"] - described["outstanding"]
    described["payments"] = list_customer_payments(invoice_id, db_path=db_path)
    return described


def list_bill_views(
    *,
    query: str = "",
    status: str = "",
    category: str = "",
    due_from: str = "",
    due_to: str = "",
    as_of: str | None = None,
    db_path: Path | None = None,
) -> list[dict]:
    """Return bills with paid amounts, remaining balances, and calculated status."""
    needle = query.strip().lower()
    views = []
    for bill in list_bills(db_path=db_path):
        if category and bill["category"] != category:
            continue
        if due_from and bill["due_date"] < due_from:
            continue
        if due_to and bill["due_date"] > due_to:
            continue
        described = describe_bill(bill["id"], as_of=as_of, db_path=db_path)
        if status and described["status"] != status:
            continue
        haystack = " ".join(
            (described["bill_number"], described["vendor_name"], described["description"], described["notes"])
        ).lower()
        if needle and needle not in haystack:
            continue
        described["paid"] = described["total_amount"] - described["outstanding"]
        views.append(described)
    return views


def bill_detail(bill_id: int, *, as_of: str | None = None, db_path: Path | None = None) -> dict:
    """Return one bill and the payments made against it."""
    described = describe_bill(bill_id, as_of=as_of, db_path=db_path)
    described["paid"] = described["total_amount"] - described["outstanding"]
    described["payments"] = list_bill_payments(bill_id, db_path=db_path)
    return described


def list_transaction_views(
    *,
    transaction_type: str | None = None,
    category: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    query: str | None = None,
    db_path: Path | None = None,
) -> list[dict]:
    """Return transactions and whether each one is locked to a payment."""
    views = []
    for transaction in list_transactions(
        transaction_type=transaction_type,
        category=category,
        start_date=start_date,
        end_date=end_date,
        query=query,
        db_path=db_path,
    ):
        link = payment_link(transaction["id"], db_path=db_path)
        transaction["payment_link"] = link
        transaction["editable"] = link is None
        views.append(transaction)
    return views


def financial_reports(*, db_path: Path | None = None) -> dict:
    """Return report sections from the same totals the dashboard uses."""
    summary = calculate_cash_flow_summary(db_path=db_path)
    transactions = list_transactions(db_path=db_path)
    history = list_payment_history(db_path=db_path)
    return {
        "summary": summary,
        "income_by_category": _category_totals(transactions, "income"),
        "expense_by_category": _category_totals(transactions, "expense"),
        "customer_payments": history["customer_payments"],
        "bill_payments": history["bill_payments"],
        "is_empty": (
            summary["total_income"] == 0
            and summary["total_expenses"] == 0
            and summary["total_customer_outstanding"] == 0
            and summary["total_bills_outstanding"] == 0
        ),
    }


def _category_totals(transactions: list[dict], transaction_type: str) -> list[dict]:
    from database.services.analytics import category_totals

    return category_totals(transactions, transaction_type)


def dashboard(*, as_of: str | None = None, db_path: Path | None = None) -> dict:
    """Return overview figures. Unpaid invoices and bills stay out of available cash."""
    summary = calculate_cash_flow_summary(db_path=db_path)
    bills = list_bill_views(as_of=as_of, db_path=db_path)
    today = as_of or date.today().isoformat()
    upcoming = [
        bill for bill in bills if bill["status"] != BILL_PAID and bill["due_date"] >= today
    ]
    overdue = [bill for bill in bills if bill["status"] == BILL_OVERDUE]
    payments = list_payment_history(db_path=db_path)["customer_payments"][:8]
    profile = get_profile(db_path=db_path)
    transactions = list_transactions(db_path=db_path)
    recent = transactions[:8]
    is_empty = (
        profile is None
        and summary["total_income"] == 0
        and summary["total_expenses"] == 0
        and summary["total_customer_outstanding"] == 0
        and summary["total_bills_outstanding"] == 0
    )
    return {
        "summary": summary,
        "recent_transactions": recent,
        "expense_by_category": _category_totals(transactions, "expense"),
        "upcoming_bills": upcoming[:8],
        "overdue_bills": overdue,
        "recent_customer_payments": payments,
        "has_profile": profile is not None,
        "is_empty": is_empty,
    }
