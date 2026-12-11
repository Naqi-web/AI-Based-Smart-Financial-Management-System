"""Critical monitoring rules. These are explicit decisions, not a prediction model."""

from dataclasses import dataclass
from datetime import date, timedelta

from database.money import format_pkr

CRITICAL = "critical"

LOW_CASH = "low_cash"
UPCOMING_SHORTAGE = "upcoming_bill_shortage"
OVERDUE_BILL = "overdue_bill"
OVERDUE_INVOICE = "overdue_invoice"
LATER_SHORTAGE = "later_bill_shortage"


@dataclass(frozen=True)
class Finding:
    """One critical condition the agent is prepared to raise."""

    fingerprint: str
    alert_type: str
    severity: str
    title: str
    description: str
    recommendation: str
    subject_type: str
    subject_id: int | None
    subject_label: str
    details: dict


def evaluate_rules(
    *,
    available: int,
    minimum_cash: int | None,
    upcoming_bill_days: int,
    invoice_overdue_days: int,
    bills: list[dict],
    invoices: list[dict],
    as_of: date,
) -> list[Finding]:
    """Return the critical conditions that are true on this date."""
    findings: list[Finding] = []
    low_cash = _low_cash(available, minimum_cash)
    if low_cash is not None:
        findings.append(low_cash)

    open_bills = [bill for bill in bills if int(bill["outstanding"]) > 0]
    window_end = as_of + timedelta(days=upcoming_bill_days)
    upcoming = [
        bill
        for bill in open_bills
        if as_of <= _due(bill) <= window_end
    ]
    upcoming.sort(key=lambda bill: (bill["due_date"], bill["bill_number"]))
    upcoming_total = sum(int(bill["outstanding"]) for bill in upcoming)
    later = [bill for bill in open_bills if _due(bill) > window_end]
    later_total = sum(int(bill["outstanding"]) for bill in later)
    window_shortage = _upcoming_shortage(available, upcoming, upcoming_total, window_end)
    if window_shortage is not None:
        findings.append(window_shortage)
    elif later_total > available - upcoming_total:
        findings.append(
            _later_shortage(available, upcoming_total, later_total, window_end, later)
        )

    overdue = [bill for bill in open_bills if _due(bill) < as_of]
    overdue.sort(key=lambda bill: (bill["due_date"], bill["bill_number"]))
    findings.extend(_overdue_bill(bill, as_of) for bill in overdue)

    for invoice in sorted(invoices, key=lambda item: (item["due_date"], item["invoice_number"])):
        if int(invoice["outstanding"]) <= 0:
            continue
        days = (as_of - _due(invoice)).days
        if days > invoice_overdue_days:
            findings.append(_overdue_invoice(invoice, days))
    return findings


def _low_cash(available: int, minimum_cash: int | None) -> Finding | None:
    if minimum_cash is None or available >= minimum_cash:
        return None
    difference = minimum_cash - available
    return Finding(
        fingerprint=LOW_CASH,
        alert_type=LOW_CASH,
        severity=CRITICAL,
        title="Available cash is below the minimum",
        description=(
            f"Available cash is {format_pkr(available)}. "
            f"The minimum you set is {format_pkr(minimum_cash)}, "
            f"so cash is {format_pkr(difference)} short."
        ),
        recommendation=(
            "Collect expected receipts or hold spending until available cash "
            "is back to the minimum you set. This agent does not move money."
        ),
        subject_type="cash",
        subject_id=None,
        subject_label="Available cash",
        details={
            "available": available,
            "minimum": minimum_cash,
            "difference": difference,
        },
    )


def _upcoming_shortage(
    available: int,
    upcoming: list[dict],
    upcoming_total: int,
    window_end: date,
) -> Finding | None:
    if not upcoming or upcoming_total <= available:
        return None
    shortage = upcoming_total - available
    lines = [_bill_line(bill) for bill in upcoming]
    return Finding(
        fingerprint=UPCOMING_SHORTAGE,
        alert_type=UPCOMING_SHORTAGE,
        severity=CRITICAL,
        title="Upcoming bills exceed available cash",
        description=(
            f"Unpaid bills due by {_show(window_end)} total {format_pkr(upcoming_total)}. "
            f"Available cash is {format_pkr(available)}, "
            f"which leaves a shortage of {format_pkr(shortage)}.\n"
            + "\n".join(lines)
        ),
        recommendation=(
            "Collect outstanding invoices or set cash aside before these bills are due. "
            "This agent does not pay bills."
        ),
        subject_type="upcoming_bills",
        subject_id=None,
        subject_label="Bills due by " + _show(window_end),
        details={
            "available": available,
            "upcoming_total": upcoming_total,
            "shortage": shortage,
            "through": window_end.isoformat(),
            "bills": [_bill_detail(bill) for bill in upcoming],
        },
    )


def _later_shortage(
    available: int,
    upcoming_total: int,
    later_total: int,
    window_end: date,
    later_bills: list[dict],
) -> Finding:
    cash_left = available - upcoming_total
    shortage = later_total - cash_left
    later_bills.sort(key=lambda bill: (bill["due_date"], bill["bill_number"]))
    lines = [_bill_line(bill) for bill in later_bills]
    return Finding(
        fingerprint=LATER_SHORTAGE,
        alert_type=LATER_SHORTAGE,
        severity=CRITICAL,
        title="Bills after the watch window exceed the cash that would remain",
        description=(
            f"Bills due by {_show(window_end)} total {format_pkr(upcoming_total)} "
            f"and fit inside available cash of {format_pkr(available)}. "
            f"Bills due after that total {format_pkr(later_total)}, "
            f"which is {format_pkr(shortage)} more than the {format_pkr(cash_left)} left.\n"
            + "\n".join(lines)
        ),
        recommendation=(
            "Plan for the bills that fall after the watch window. "
            "They are not due inside it, and this agent does not pay them."
        ),
        subject_type="open_bills",
        subject_id=None,
        subject_label="Bills due after " + _show(window_end),
        details={
            "available": available,
            "upcoming_total": upcoming_total,
            "later_total": later_total,
            "cash_left": cash_left,
            "shortage": shortage,
            "after": window_end.isoformat(),
            "bills": [_bill_detail(bill) for bill in later_bills],
        },
    )


def _overdue_bill(bill: dict, as_of: date) -> Finding:
    due = _due(bill)
    days = (as_of - due).days
    outstanding = int(bill["outstanding"])
    day_word = "day" if days == 1 else "days"
    return Finding(
        fingerprint=f"{OVERDUE_BILL}:{bill['id']}",
        alert_type=OVERDUE_BILL,
        severity=CRITICAL,
        title=f"Bill {bill['bill_number']} is overdue",
        description=(
            f"{bill['bill_number']} from {bill['vendor_name']} was due on {_show(due)}. "
            f"It is {days} {day_word} overdue, and {format_pkr(outstanding)} is still unpaid."
        ),
        recommendation=(
            "Pay or dispute the remaining balance. "
            "A bill due today is not treated as overdue, and this agent does not pay it."
        ),
        subject_type="bill",
        subject_id=int(bill["id"]),
        subject_label=str(bill["bill_number"]),
        details={
            "bill_number": bill["bill_number"],
            "vendor_name": bill["vendor_name"],
            "outstanding": outstanding,
            "due_date": due.isoformat(),
            "days_overdue": days,
        },
    )


def _overdue_invoice(invoice: dict, days: int) -> Finding:
    due = _due(invoice)
    outstanding = int(invoice["outstanding"])
    day_word = "day" if days == 1 else "days"
    customer = invoice.get("customer_name") or "Customer"
    return Finding(
        fingerprint=f"{OVERDUE_INVOICE}:{invoice['id']}",
        alert_type=OVERDUE_INVOICE,
        severity=CRITICAL,
        title=f"Invoice {invoice['invoice_number']} is seriously overdue",
        description=(
            f"{customer} still owes {format_pkr(outstanding)} on {invoice['invoice_number']}. "
            f"It was due on {_show(due)} and is {days} {day_word} overdue."
        ),
        recommendation="Contact the customer and collect the remaining balance.",
        subject_type="invoice",
        subject_id=int(invoice["id"]),
        subject_label=f"{customer} · {invoice['invoice_number']}",
        details={
            "customer_name": customer,
            "invoice_number": invoice["invoice_number"],
            "outstanding": outstanding,
            "due_date": due.isoformat(),
            "days_overdue": days,
        },
    )


def _bill_line(bill: dict) -> str:
    return (
        f"{bill['bill_number']} · {bill['vendor_name']} · due {_show(_due(bill))} · "
        f"{format_pkr(int(bill['outstanding']))}"
    )


def _bill_detail(bill: dict) -> dict:
    return {
        "bill_number": bill["bill_number"],
        "vendor_name": bill["vendor_name"],
        "due_date": bill["due_date"],
        "outstanding": int(bill["outstanding"]),
    }


def _due(record: dict) -> date:
    return date.fromisoformat(record["due_date"])


def _show(value: date) -> str:
    return f"{value.day} {value.strftime('%b %Y')}"
