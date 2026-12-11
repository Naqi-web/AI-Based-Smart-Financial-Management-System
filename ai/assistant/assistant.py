"""A local keyword-and-pattern financial assistant (CLO 5).

``answer(question)`` normalises the text, scores every intent in ``intents.py``
by matching keywords, then fills a response template with figures read from
the database through the existing services. It never writes and never guesses
a figure: every number in a reply comes from stored records.

When no keyword matches, it replies the way ELIZA did, by admitting it did not
understand and suggesting questions it can handle.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from ai.assistant.intents import INTENTS, INTENTS_BY_NAME, PERIOD_PATTERNS
from database.money import format_pkr
from database.repositories.customer_repository import list_customers
from database.services.analytics import build_view, period_label, resolve_period
from database.services.catalog import list_bill_views, list_invoice_views
from database.services.financial_service import calculate_cash_flow_summary, customer_outstanding

MIN_SCORE = 2
DUE_SOON_DAYS = 7
LIST_LIMIT = 5


@dataclass(frozen=True)
class Reply:
    intent: str
    text: str
    score: int


def normalise(question: str) -> str:
    text = question.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return f" {re.sub(r'\s+', ' ', text).strip()} "


def classify(question: str) -> tuple[str | None, int]:
    """Return the best intent name and its keyword score."""
    text = normalise(question)
    best_name, best_score = None, 0
    for intent in INTENTS:
        score = sum(weight for word, weight in intent.keywords.items() if f" {word} " in text)
        if score > best_score:
            best_name, best_score = intent.name, score
    if best_score < MIN_SCORE:
        return None, best_score
    return best_name, best_score


def detect_period(question: str, default: str = "all") -> str:
    text = normalise(question)
    for key, phrases in PERIOD_PATTERNS:
        if any(f" {phrase} " in text for phrase in phrases):
            return key
    return default


def answer(question: str, *, today: date | None = None, db_path: Path | None = None) -> Reply:
    """Answer one question from stored records."""
    current = today or date.today()
    if not question.strip():
        return Reply("empty", "Type a question about your finances, for example: " + _examples(3), 0)
    customer = _mentioned_customer(question, db_path)
    if customer is not None and _asks_about_customer(question):
        return Reply("customer_balance", _customer_balance(customer, current, db_path), 5)
    intent, score = classify(question)
    if intent is None:
        return Reply(
            "unknown",
            "I'm not sure I understood that. I answer questions about your own records using keywords. "
            "Try: " + _examples(4),
            score,
        )
    handler = _HANDLERS[intent]
    return Reply(intent, handler(question, current, db_path), score)


# ----------------------------------------------------------------- handlers

def _greeting(_q, _today, _db) -> str:
    return "Hello. Ask me about your balance, income, expenses, bills, or customer payments."


def _help(_q, _today, _db) -> str:
    return "I can answer questions like: " + _examples(len(INTENTS))


def _balance(_q, _today, db) -> str:
    s = calculate_cash_flow_summary(db_path=db)
    return (
        f"Your available balance is {format_pkr(s['available_balance'])}. "
        f"That is the opening balance of {format_pkr(s['opening_balance'])}, plus income of "
        f"{format_pkr(s['total_income'])}, minus expenses of {format_pkr(s['total_expenses'])}. "
        "Unpaid invoices and unpaid bills are not included."
    )


def _income(q, today, db) -> str:
    period = detect_period(q)
    view = build_view(period=period, today=today, db_path=db)
    label = _period_phrase(period, today)
    text = f"Your income {label} is {format_pkr(view['period_totals']['income'])}."
    top = sorted(view["income_by_category"], key=lambda r: -r["amount"])[:3]
    if top:
        text += " Largest sources: " + ", ".join(f"{_label(r['category'])} {format_pkr(r['amount'])}" for r in top) + "."
    return text


def _expenses(q, today, db) -> str:
    period = detect_period(q)
    view = build_view(period=period, today=today, db_path=db)
    label = _period_phrase(period, today)
    text = f"You spent {format_pkr(view['period_totals']['expenses'])} {label}."
    top = sorted(view["expense_by_category"], key=lambda r: -r["amount"])[:3]
    if top:
        text += " Largest categories: " + ", ".join(f"{_label(r['category'])} {format_pkr(r['amount'])}" for r in top) + "."
    return text


def _profit(q, today, db) -> str:
    period = detect_period(q)
    totals = build_view(period=period, today=today, db_path=db)["period_totals"]
    net = totals["net_cash_flow"]
    word = "surplus" if net >= 0 else "shortfall"
    amount = format_pkr(abs(net))
    return (
        f"Your net cash flow {_period_phrase(period, today)} is a {word} of {amount}: "
        f"income {format_pkr(totals['income'])} minus expenses {format_pkr(totals['expenses'])}."
    )


def _top_expense(q, today, db) -> str:
    period = detect_period(q)
    rows = build_view(period=period, today=today, db_path=db)["expense_by_category"]
    if not rows:
        return f"No expenses are recorded {_period_phrase(period, today)}."
    top = max(rows, key=lambda r: r["amount"])
    return f"Your biggest expense category {_period_phrase(period, today)} is {_label(top['category'])} at {format_pkr(top['amount'])}."


def _pending_bills(_q, today, db) -> str:
    bills = [b for b in list_bill_views(as_of=today.isoformat(), db_path=db) if int(b["outstanding"]) > 0]
    if not bills:
        return "You have no unpaid bills."
    bills.sort(key=lambda b: b["due_date"])
    total = sum(int(b["outstanding"]) for b in bills)
    lines = [f"{b['bill_number']} ({b['vendor_name']}) {format_pkr(int(b['outstanding']))}, due {b['due_date']}, {b['status']}" for b in bills[:LIST_LIMIT]]
    more = f" and {len(bills) - LIST_LIMIT} more" if len(bills) > LIST_LIMIT else ""
    return f"You have {_n(len(bills), 'unpaid bill')} totalling {format_pkr(total)}: " + "; ".join(lines) + more + "."


def _due_soon(_q, today, db) -> str:
    end = (today + timedelta(days=DUE_SOON_DAYS)).isoformat()
    bills = [
        b for b in list_bill_views(as_of=today.isoformat(), db_path=db)
        if int(b["outstanding"]) > 0 and today.isoformat() <= b["due_date"] <= end
    ]
    if not bills:
        return f"No unpaid bills are due in the next {DUE_SOON_DAYS} days."
    bills.sort(key=lambda b: b["due_date"])
    total = sum(int(b["outstanding"]) for b in bills)
    cash = calculate_cash_flow_summary(db_path=db)["available_balance"]
    lines = [f"{b['bill_number']} ({b['vendor_name']}) {format_pkr(int(b['outstanding']))} due {b['due_date']}" for b in bills]
    text = f"{_n(len(bills), 'bill')} totalling {format_pkr(total)} {_be(len(bills))} due in the next {DUE_SOON_DAYS} days: " + "; ".join(lines) + "."
    if total > cash:
        text += f" That is {format_pkr(total - cash)} more than your available cash."
    return text


def _overdue_bills(_q, today, db) -> str:
    bills = [b for b in list_bill_views(as_of=today.isoformat(), db_path=db) if b["status"] == "Overdue"]
    if not bills:
        return "You have no overdue bills."
    bills.sort(key=lambda b: b["due_date"])
    total = sum(int(b["outstanding"]) for b in bills)
    lines = [f"{b['bill_number']} ({b['vendor_name']}) {format_pkr(int(b['outstanding']))}, due {b['due_date']}" for b in bills[:LIST_LIMIT]]
    return f"{_n(len(bills), 'bill')} {_be(len(bills))} overdue, totalling {format_pkr(total)}: " + "; ".join(lines) + "."


def _overdue_payments(_q, today, db) -> str:
    invoices = [i for i in list_invoice_views(as_of=today.isoformat(), db_path=db) if i["status"] == "Overdue"]
    if not invoices:
        return "No customer invoices are overdue."
    invoices.sort(key=lambda i: i["due_date"])
    total = sum(int(i["outstanding"]) for i in invoices)
    lines = []
    for i in invoices[:LIST_LIMIT]:
        days = (today - date.fromisoformat(i["due_date"])).days
        lines.append(f"{i['customer_name']} owes {format_pkr(int(i['outstanding']))} on {i['invoice_number']} ({days} days overdue)")
    return f"{_n(len(invoices), 'customer invoice')} {_be(len(invoices))} overdue, totalling {format_pkr(total)}: " + "; ".join(lines) + "."


def _receivables(_q, _today, db) -> str:
    total = calculate_cash_flow_summary(db_path=db)["total_customer_outstanding"]
    owing = []
    for c in list_customers(db_path=db):
        amount = customer_outstanding(c["id"], db_path=db)
        if amount > 0:
            owing.append((amount, c["name"]))
    owing.sort(reverse=True)
    if not owing:
        return "Customers owe you nothing at the moment."
    lines = ", ".join(f"{name} {format_pkr(amount)}" for amount, name in owing[:LIST_LIMIT])
    return f"Customers owe you {format_pkr(total)} in total. Largest balances: {lines}."


def _risk(_q, today, db) -> str:
    from ai.risk_detection import assess_risk

    report = assess_risk(as_of=today, db_path=db)
    high = [c for c in report.customers if c.level == "High"]
    text = f"Your cash position is {report.cash.level} risk."
    if report.cash.fired:
        text += " " + " ".join(rule.explanation for rule in report.cash.fired[:2])
    if high:
        text += " High-risk customers: " + ", ".join(f"{c.customer_name} ({format_pkr(c.outstanding)})" for c in high[:LIST_LIMIT]) + "."
    else:
        text += " No customer is classified as high risk."
    return text + " These are rule-based flags for review, not final judgements."


def _prediction(_q, today, db) -> str:
    from ai.prediction.predictor import predict_open_invoices

    predictions = [p for p in predict_open_invoices(as_of=today, db_path=db) if p.likely_late]
    if not predictions:
        return "The KNN model does not predict a late payment for any open invoice."
    lines = [f"{p.customer_name} on {p.invoice_number} ({p.late_share:.0%} of similar records were late)" for p in predictions[:LIST_LIMIT]]
    return "The KNN model estimates these invoices may be paid late: " + "; ".join(lines) + ". Treat this as an estimate, not a fact."


_HANDLERS = {
    "greeting": _greeting,
    "help": _help,
    "balance": _balance,
    "income": _income,
    "expenses": _expenses,
    "profit": _profit,
    "top_expense": _top_expense,
    "pending_bills": _pending_bills,
    "due_soon": _due_soon,
    "overdue_bills": _overdue_bills,
    "overdue_payments": _overdue_payments,
    "receivables": _receivables,
    "risk": _risk,
    "prediction": _prediction,
}


# ----------------------------------------------------------------- helpers

def _mentioned_customer(question: str, db: Path | None) -> dict | None:
    text = normalise(question)
    best = None
    for customer in list_customers(db_path=db):
        name = normalise(customer["name"]).strip()
        if name and f" {name} " in text:
            if best is None or len(name) > len(normalise(best["name"]).strip()):
                best = customer
    if best is not None:
        return best
    reserved = {word for intent in INTENTS for word in intent.keywords}
    for customer in list_customers(db_path=db):
        parts = [p for p in normalise(customer["name"]).split() if len(p) >= 3 and p not in reserved]
        if any(f" {p} " in text or f" {p}'s " in text for p in parts):
            return customer
    return None


def _asks_about_customer(question: str) -> bool:
    text = normalise(question)
    return any(f" {w} " in text for w in ("owe", "owes", "balance", "outstanding", "due", "pay", "paid", "invoice", "invoices", "much"))


def _customer_balance(customer: dict, today: date, db: Path | None) -> str:
    owed = customer_outstanding(customer["id"], db_path=db)
    if owed == 0:
        return f"{customer['name']} has no outstanding balance."
    overdue = [
        i for i in list_invoice_views(customer_id=customer["id"], as_of=today.isoformat(), db_path=db)
        if i["status"] == "Overdue"
    ]
    text = f"{customer['name']} owes {format_pkr(owed)}."
    if overdue:
        text += f" {_n(len(overdue), 'invoice')} {_be(len(overdue))} overdue, totalling {format_pkr(sum(int(i['outstanding']) for i in overdue))}."
    return text


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}" + ("" if count == 1 else "s")


def _be(count: int) -> str:
    return "is" if count == 1 else "are"


def _period_phrase(period: str, today: date) -> str:
    if period == "all":
        return "in total (all time)"
    start, end = resolve_period(period, today=today)
    label = period_label(period, start, end).lower()
    return f"{label} ({start.isoformat()} to {end.isoformat()})"


def _label(category: str) -> str:
    from ui.formatting import category_label

    return category_label(category)


def _examples(count: int) -> str:
    return " | ".join(f"\"{intent.example}\"" for intent in INTENTS[2:2 + count] if intent.example)
