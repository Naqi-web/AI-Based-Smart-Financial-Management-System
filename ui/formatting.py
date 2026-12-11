"""Display helpers for dates, money, and category names."""

from datetime import date, datetime

from database.constants import BILL_CATEGORIES
from database.errors import ValidationError
from database.money import format_pkr, from_minor_units, to_minor_units

INCOME_CATEGORIES = (
    ("sales", "Sales"),
    ("services", "Services"),
    ("other_income", "Other income"),
)

EXPENSE_CATEGORIES = (
    ("warehouse_rent", "Warehouse rent"),
    ("electricity", "Electricity"),
    ("gas", "Gas"),
    ("water", "Water"),
    ("salaries", "Salaries"),
    ("maintenance", "Maintenance"),
    ("transportation", "Transportation"),
    ("other", "Other expenses"),
)

RECEIPT_CATEGORY = ("customer_receipt", "Customer receipt")

BILL_CATEGORY_OPTIONS = tuple(
    (
        key,
        {
            "warehouse_rent": "Warehouse rent",
            "electricity": "Electricity",
            "gas": "Gas",
            "water": "Water",
            "salaries": "Salaries",
            "maintenance": "Maintenance",
            "other": "Other",
        }[key],
    )
    for key in BILL_CATEGORIES
)

PAYMENT_METHODS = (
    ("cash", "Cash"),
    ("bank_transfer", "Bank transfer"),
    ("card", "Card"),
    ("other", "Other"),
)

_CATEGORY_LABELS = {
    key: label for key, label in (*INCOME_CATEGORIES, *EXPENSE_CATEGORIES, RECEIPT_CATEGORY)
}


def category_label(key: str) -> str:
    """Return a readable category name for income and expenses."""
    return _CATEGORY_LABELS.get(key, key.replace("_", " ").capitalize())


def bill_category_label(key: str) -> str:
    """Return a readable bill category. Bill 'other' stays distinct from other expenses."""
    return dict(BILL_CATEGORY_OPTIONS).get(key, category_label(key))


def method_label(key: str) -> str:
    """Return a readable payment method."""
    return dict(PAYMENT_METHODS).get(key, key.replace("_", " ").capitalize() if key else "—")


def parse_amount(text: str) -> int:
    """Convert a typed PKR amount into paisa."""
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        raise ValidationError("Amount is required.")
    return to_minor_units(cleaned)


def money(minor: int) -> str:
    """Format paisa for the interface."""
    return format_pkr(minor)


def major_text(minor: int) -> str:
    """Return a PKR amount suitable for an editable text field."""
    return f"{from_minor_units(minor):.2f}"


def iso_date(value: date) -> str:
    """Store a date input as YYYY-MM-DD."""
    return value.isoformat()


def month_label(month: str) -> str:
    """Turn 2026-12 into Dec 2026."""
    return datetime.strptime(month, "%Y-%m").strftime("%b %Y")


def partial_overdue_note(status: str, total: int, outstanding: int, *, kind: str) -> str | None:
    """Explain a remaining balance that is also overdue."""
    paid = total - outstanding
    if status == "Overdue" and paid > 0 and outstanding > 0:
        return f"This {kind} is overdue, and {money(outstanding)} is still unpaid after a partial payment."
    return None
