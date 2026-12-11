"""Apply the CLO 3 rules to stored records.

The result classifies each open customer invoice, each customer, and the
business cash position as Low, Medium, or High risk, and lists the rules that
fired so the owner can see why. A High label is a prompt for review, not a
judgement that a customer is unreliable.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from ai.history import InvoiceHistory, load_invoice_history
from ai.risk_detection.rules import (
    BILL_WINDOW_DAYS,
    CASH_RULES,
    HIGH,
    INVOICE_RULES,
    LEVEL_ORDER,
    LOW,
    MEDIUM,
    Rule,
    cash_facts,
    infer,
    invoice_facts,
)
from database.repositories.monitoring_repository import get_settings
from database.services.catalog import list_bill_views
from database.services.financial_service import calculate_cash_flow_summary


@dataclass(frozen=True)
class InvoiceRisk:
    invoice_id: int
    invoice_number: str
    customer_id: int
    customer_name: str
    outstanding: int
    due_date: str
    days_overdue: int
    earlier_late: int
    level: str
    facts: dict[str, bool]
    fired: list[Rule]


@dataclass(frozen=True)
class CustomerRisk:
    customer_id: int
    customer_name: str
    outstanding: int
    open_invoices: int
    earlier_late: int
    max_days_overdue: int
    level: str
    reasons: list[str]


@dataclass(frozen=True)
class CashRisk:
    level: str
    facts: dict[str, bool]
    fired: list[Rule]
    figures: dict[str, int]


@dataclass(frozen=True)
class RiskReport:
    as_of: str
    cash: CashRisk
    customers: list[CustomerRisk]
    invoices: list[InvoiceRisk]
    counts: dict[str, int] = field(default_factory=dict)


def assess_invoices(history: list[InvoiceHistory], as_of: date) -> list[InvoiceRisk]:
    """Classify every open invoice."""
    open_items = [item for item in history if item.is_open]
    balances: dict[int, int] = {}
    for item in open_items:
        balances[item.customer_id] = balances.get(item.customer_id, 0) + item.outstanding
    results = []
    for item in open_items:
        earlier_late = sum(
            1
            for other in history
            if other.customer_id == item.customer_id and other.was_late()
        )
        days = max(0, (as_of - item.due_date).days)
        facts = invoice_facts(
            customer_outstanding=balances[item.customer_id],
            days_overdue=days,
            earlier_late=earlier_late,
        )
        level, fired = infer(INVOICE_RULES, facts)
        results.append(
            InvoiceRisk(
                invoice_id=item.invoice_id,
                invoice_number=item.invoice_number,
                customer_id=item.customer_id,
                customer_name=item.customer_name,
                outstanding=item.outstanding,
                due_date=item.due_date.isoformat(),
                days_overdue=days,
                earlier_late=earlier_late,
                level=level,
                facts=facts,
                fired=fired,
            )
        )
    results.sort(key=lambda r: (-LEVEL_ORDER[r.level], -r.days_overdue, -r.outstanding, r.invoice_number))
    return results


def assess_customers(history: list[InvoiceHistory], invoices: list[InvoiceRisk]) -> list[CustomerRisk]:
    """A customer takes the highest level among their open invoices."""
    names = {item.customer_id: item.customer_name for item in history}
    late = {}
    for item in history:
        if item.was_late():
            late[item.customer_id] = late.get(item.customer_id, 0) + 1
    grouped: dict[int, list[InvoiceRisk]] = {}
    for risk in invoices:
        grouped.setdefault(risk.customer_id, []).append(risk)
    results = []
    for customer_id, name in names.items():
        items = grouped.get(customer_id, [])
        level = LOW
        reasons: list[str] = []
        for risk in items:
            if LEVEL_ORDER[risk.level] > LEVEL_ORDER[level]:
                level = risk.level
            for rule in risk.fired:
                text = f"{rule.rule_id}: {rule.explanation}"
                if text not in reasons:
                    reasons.append(text)
        if not reasons:
            reasons.append("No HIGH or MEDIUM rule fired.")
        results.append(
            CustomerRisk(
                customer_id=customer_id,
                customer_name=name,
                outstanding=sum(r.outstanding for r in items),
                open_invoices=len(items),
                earlier_late=late.get(customer_id, 0),
                max_days_overdue=max((r.days_overdue for r in items), default=0),
                level=level,
                reasons=reasons,
            )
        )
    results.sort(key=lambda c: (-LEVEL_ORDER[c.level], -c.outstanding, c.customer_name))
    return results


def assess_cash(
    *,
    available: int,
    minimum_cash: int | None,
    bills: list[dict],
    invoices: list[InvoiceRisk],
    as_of: date,
) -> CashRisk:
    """Classify the business cash position."""
    open_bills = [bill for bill in bills if int(bill["outstanding"]) > 0]
    window_end = (as_of + timedelta(days=BILL_WINDOW_DAYS)).isoformat()
    today = as_of.isoformat()
    bills_outstanding = sum(int(bill["outstanding"]) for bill in open_bills)
    near = sum(int(bill["outstanding"]) for bill in open_bills if bill["due_date"] <= window_end)
    overdue_bills = [bill for bill in open_bills if bill["due_date"] < today]
    receivables = sum(r.outstanding for r in invoices)
    overdue_receivables = sum(r.outstanding for r in invoices if r.days_overdue > 0)
    facts = cash_facts(
        available=available,
        minimum_cash=minimum_cash,
        bills_outstanding=bills_outstanding,
        near_bills_outstanding=near,
        overdue_bill_count=len(overdue_bills),
        receivables=receivables,
        overdue_receivables=overdue_receivables,
    )
    level, fired = infer(CASH_RULES, facts)
    return CashRisk(
        level=level,
        facts=facts,
        fired=fired,
        figures={
            "available": available,
            "bills_outstanding": bills_outstanding,
            "near_bills_outstanding": near,
            "overdue_bills": len(overdue_bills),
            "receivables": receivables,
            "overdue_receivables": overdue_receivables,
        },
    )


def assess_risk(*, as_of: date | None = None, db_path: Path | None = None) -> RiskReport:
    """Read the stored records and classify every risk. Nothing is written."""
    today = as_of or date.today()
    history = load_invoice_history(as_of=today, db_path=db_path)
    invoices = assess_invoices(history, today)
    customers = assess_customers(history, invoices)
    summary = calculate_cash_flow_summary(db_path=db_path)
    settings = get_settings(db_path=db_path)
    cash = assess_cash(
        available=int(summary["available_balance"]),
        minimum_cash=settings["minimum_cash"],
        bills=list_bill_views(as_of=today.isoformat(), db_path=db_path),
        invoices=invoices,
        as_of=today,
    )
    counts = {level: sum(1 for c in customers if c.level == level) for level in (HIGH, MEDIUM, LOW)}
    return RiskReport(as_of=today.isoformat(), cash=cash, customers=customers, invoices=invoices, counts=counts)
