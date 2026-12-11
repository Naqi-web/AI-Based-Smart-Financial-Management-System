"""Period reports built from the stored ledger.

Income and expenses follow the selected dates. Available cash, customer
outstanding, and bills outstanding stay the current balances. A customer
receipt is already an income transaction, and a bill payment is already an
expense transaction, so those payments are not added a second time.
"""

import csv
import io
from datetime import date, timedelta
from pathlib import Path

from database.constants import BILL_OVERDUE, BILL_PAID
from database.errors import ValidationError
from database.money import from_minor_units
from database.repositories.transaction_repository import list_transactions
from database.services.financial_service import calculate_cash_flow_summary
from database.validation import require_date

PERIODS = (
    ("all", "All time"),
    ("today", "Today"),
    ("this_week", "This week"),
    ("this_month", "This month"),
    ("last_month", "Last month"),
    ("this_year", "This year"),
    ("custom", "Custom range"),
)

REPORTS = (
    "income",
    "expenses",
    "cash",
    "customers",
    "bills",
    "monthly",
)


def resolve_period(
    period: str,
    *,
    start: str | None = None,
    end: str | None = None,
    today: date | None = None,
) -> tuple[date | None, date | None]:
    """Return an inclusive date range. All time has no bounds."""
    current = today or date.today()
    if period == "all":
        return None, None
    if period == "today":
        return current, current
    if period == "this_week":
        start_day = current - timedelta(days=current.weekday())
        return start_day, start_day + timedelta(days=6)
    if period == "this_month":
        return _month_bounds(current.year, current.month)
    if period == "last_month":
        first_of_this_month = current.replace(day=1)
        previous = first_of_this_month - timedelta(days=1)
        return _month_bounds(previous.year, previous.month)
    if period == "this_year":
        return date(current.year, 1, 1), date(current.year, 12, 31)
    if period == "custom":
        if not start or not end:
            raise ValidationError("Choose a start date and an end date.")
        start_day = date.fromisoformat(require_date(start, "Start date"))
        end_day = date.fromisoformat(require_date(end, "End date"))
        if end_day < start_day:
            raise ValidationError("The end date cannot be earlier than the start date.")
        return start_day, end_day
    allowed = ", ".join(key for key, _label in PERIODS)
    raise ValidationError(f"Period must be one of: {allowed}.")


def period_label(period: str, start: date | None, end: date | None) -> str:
    """Return the name shown beside a report."""
    names = dict(PERIODS)
    if period == "custom" and start is not None and end is not None:
        return f"{start.isoformat()} to {end.isoformat()}"
    return names.get(period, period)


def category_totals(transactions: list[dict], transaction_type: str) -> list[dict]:
    """Sum one transaction type by category. Each transaction is counted once."""
    totals: dict[str, int] = {}
    for transaction in transactions:
        if transaction["transaction_type"] != transaction_type:
            continue
        category = transaction["category"]
        totals[category] = totals.get(category, 0) + int(transaction["amount"])
    return [
        {"category": category, "amount": amount}
        for category, amount in sorted(totals.items())
    ]


def build_view(
    *,
    period: str = "all",
    start: str | None = None,
    end: str | None = None,
    today: date | None = None,
    db_path: Path | None = None,
) -> dict:
    """Return current balances and the figures that belong to one period."""
    start_day, end_day = resolve_period(period, start=start, end=end, today=today)
    as_of = (today or date.today()).isoformat()
    summary = calculate_cash_flow_summary(db_path=db_path)
    transactions = list_transactions(
        start_date=None if start_day is None else start_day.isoformat(),
        end_date=None if end_day is None else end_day.isoformat(),
        db_path=db_path,
    )
    income = _sum_type(transactions, "income")
    expenses = _sum_type(transactions, "expense")
    invoices = _open_invoices(start_day, end_day, as_of=as_of, db_path=db_path)
    bills = _bills_in_period(start_day, end_day, as_of=as_of, db_path=db_path)
    paid = [bill for bill in bills if bill["status"] == BILL_PAID]
    unpaid = [bill for bill in bills if int(bill["outstanding"]) > 0]
    overdue = [bill for bill in bills if bill["status"] == BILL_OVERDUE]
    return {
        "period": {
            "key": period,
            "label": period_label(period, start_day, end_day),
            "start": None if start_day is None else start_day.isoformat(),
            "end": None if end_day is None else end_day.isoformat(),
        },
        "current": {
            "opening_balance": summary["opening_balance"],
            "total_income": summary["total_income"],
            "total_expenses": summary["total_expenses"],
            "net_cash_flow": summary["net_cash_flow"],
            "available_balance": summary["available_balance"],
            "customer_outstanding": summary["total_customer_outstanding"],
            "bills_outstanding": summary["total_bills_outstanding"],
        },
        "period_totals": {
            "income": income,
            "expenses": expenses,
            "net_cash_flow": income - expenses,
        },
        "monthly": _monthly(transactions),
        "income_by_category": category_totals(transactions, "income"),
        "expense_by_category": category_totals(transactions, "expense"),
        "income_transactions": [row for row in transactions if row["transaction_type"] == "income"],
        "expense_transactions": [row for row in transactions if row["transaction_type"] == "expense"],
        "invoices": invoices,
        "invoice_outstanding": sum(int(row["outstanding"]) for row in invoices),
        "bills": bills,
        "paid_bills": paid,
        "unpaid_bills": unpaid,
        "overdue_bills": overdue,
        "paid_bill_total": sum(int(row["total_amount"]) for row in paid),
        "unpaid_bill_outstanding": sum(int(row["outstanding"]) for row in unpaid),
        "overdue_bill_outstanding": sum(int(row["outstanding"]) for row in overdue),
    }


def report_csv(report: str, view: dict) -> str:
    """Serialize one report. Amounts are PKR major units from the stored paisa."""
    if report not in REPORTS:
        allowed = ", ".join(REPORTS)
        raise ValidationError(f"Report must be one of: {allowed}.")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    period = view["period"]
    writer.writerow(["Report", report])
    writer.writerow(["Period", period["label"]])
    writer.writerow(["From", period["start"] or ""])
    writer.writerow(["To", period["end"] or ""])
    writer.writerow(["Currency", "PKR"])
    writer.writerow([])
    {
        "income": _income_csv,
        "expenses": _expense_csv,
        "cash": _cash_csv,
        "customers": _customer_csv,
        "bills": _bills_csv,
        "monthly": _monthly_csv,
    }[report](writer, view)
    return buffer.getvalue()


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    start_day = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    return start_day, next_month - timedelta(days=1)


def _sum_type(transactions: list[dict], transaction_type: str) -> int:
    return sum(int(row["amount"]) for row in transactions if row["transaction_type"] == transaction_type)


def _monthly(transactions: list[dict]) -> list[dict]:
    buckets: dict[str, dict[str, int]] = {}
    for transaction in transactions:
        month = str(transaction["transaction_date"])[:7]
        bucket = buckets.setdefault(month, {"income": 0, "expenses": 0})
        if transaction["transaction_type"] == "income":
            bucket["income"] += int(transaction["amount"])
        else:
            bucket["expenses"] += int(transaction["amount"])
    rows = []
    for month in sorted(buckets):
        income = buckets[month]["income"]
        expenses = buckets[month]["expenses"]
        rows.append({"month": month, "income": income, "expenses": expenses, "net": income - expenses})
    return rows


def _open_invoices(start: date | None, end: date | None, *, as_of: str, db_path: Path | None) -> list[dict]:
    from database.services.catalog import list_invoice_views

    invoices = [
        invoice
        for invoice in list_invoice_views(as_of=as_of, db_path=db_path)
        if int(invoice["outstanding"]) > 0 and _in_range(invoice["issue_date"], start, end)
    ]
    invoices.sort(key=lambda row: (row["issue_date"], row["invoice_number"]))
    return invoices


def _bills_in_period(start: date | None, end: date | None, *, as_of: str, db_path: Path | None) -> list[dict]:
    from database.services.catalog import list_bill_views

    bills = [
        bill
        for bill in list_bill_views(as_of=as_of, db_path=db_path)
        if _in_range(bill["issue_date"], start, end)
    ]
    bills.sort(key=lambda row: (row["issue_date"], row["bill_number"]))
    return bills


def _in_range(value: str, start: date | None, end: date | None) -> bool:
    if start is None or end is None:
        return True
    return start.isoformat() <= value <= end.isoformat()


def _amount(minor: int) -> str:
    return f"{from_minor_units(int(minor)):.2f}"


def _income_csv(writer: csv.writer, view: dict) -> None:
    writer.writerow(["Income in period", _amount(view["period_totals"]["income"])])
    writer.writerow(["All income", _amount(view["current"]["total_income"])])
    writer.writerow([])
    writer.writerow(["Category", "Amount (PKR)"])
    for row in view["income_by_category"]:
        writer.writerow([row["category"], _amount(row["amount"])])
    writer.writerow([])
    writer.writerow(["Date", "Description", "Category", "Amount (PKR)"])
    for row in view["income_transactions"]:
        writer.writerow([
            row["transaction_date"],
            row["description"],
            row["category"],
            _amount(row["amount"]),
        ])


def _expense_csv(writer: csv.writer, view: dict) -> None:
    writer.writerow(["Expenses in period", _amount(view["period_totals"]["expenses"])])
    writer.writerow(["All expenses", _amount(view["current"]["total_expenses"])])
    writer.writerow([])
    writer.writerow(["Category", "Amount (PKR)"])
    for row in view["expense_by_category"]:
        writer.writerow([row["category"], _amount(row["amount"])])
    writer.writerow([])
    writer.writerow(["Date", "Description", "Category", "Amount (PKR)"])
    for row in view["expense_transactions"]:
        writer.writerow([
            row["transaction_date"],
            row["description"],
            row["category"],
            _amount(row["amount"]),
        ])


def _cash_csv(writer: csv.writer, view: dict) -> None:
    current = view["current"]
    totals = view["period_totals"]
    writer.writerow(["Available cash (current)", _amount(current["available_balance"])])
    writer.writerow(["Opening balance (current)", _amount(current["opening_balance"])])
    writer.writerow(["Income in period", _amount(totals["income"])])
    writer.writerow(["Expenses in period", _amount(totals["expenses"])])
    writer.writerow(["Net cash flow in period", _amount(totals["net_cash_flow"])])
    writer.writerow([])
    writer.writerow(["Month", "Income (PKR)", "Expenses (PKR)", "Net (PKR)"])
    for row in view["monthly"]:
        writer.writerow([row["month"], _amount(row["income"]), _amount(row["expenses"]), _amount(row["net"])])


def _customer_csv(writer: csv.writer, view: dict) -> None:
    writer.writerow(["Current customer outstanding", _amount(view["current"]["customer_outstanding"])])
    writer.writerow(["Remaining on listed invoices", _amount(view["invoice_outstanding"])])
    writer.writerow([])
    writer.writerow([
        "Invoice",
        "Customer",
        "Issue date",
        "Due date",
        "Total (PKR)",
        "Paid (PKR)",
        "Remaining (PKR)",
        "Status",
    ])
    for row in view["invoices"]:
        writer.writerow([
            row["invoice_number"],
            row["customer_name"],
            row["issue_date"],
            row["due_date"],
            _amount(row["total_amount"]),
            _amount(row["paid"]),
            _amount(row["outstanding"]),
            row["status"],
        ])


def _bills_csv(writer: csv.writer, view: dict) -> None:
    writer.writerow(["Current bills outstanding", _amount(view["current"]["bills_outstanding"])])
    writer.writerow(["Paid bills total", _amount(view["paid_bill_total"])])
    writer.writerow(["Unpaid bills outstanding", _amount(view["unpaid_bill_outstanding"])])
    writer.writerow(["Overdue bills outstanding", _amount(view["overdue_bill_outstanding"])])
    writer.writerow([])
    writer.writerow([
        "Bill",
        "Vendor",
        "Category",
        "Issue date",
        "Due date",
        "Total (PKR)",
        "Paid (PKR)",
        "Remaining (PKR)",
        "Status",
    ])
    for row in view["bills"]:
        writer.writerow([
            row["bill_number"],
            row["vendor_name"],
            row["category"],
            row["issue_date"],
            row["due_date"],
            _amount(row["total_amount"]),
            _amount(row["paid"]),
            _amount(row["outstanding"]),
            row["status"],
        ])


def _monthly_csv(writer: csv.writer, view: dict) -> None:
    totals = view["period_totals"]
    writer.writerow(["Income in period", _amount(totals["income"])])
    writer.writerow(["Expenses in period", _amount(totals["expenses"])])
    writer.writerow(["Net cash flow in period", _amount(totals["net_cash_flow"])])
    writer.writerow([])
    writer.writerow(["Month", "Income (PKR)", "Expenses (PKR)", "Net (PKR)"])
    for row in view["monthly"]:
        writer.writerow([row["month"], _amount(row["income"]), _amount(row["expenses"]), _amount(row["net"])])
