"""Shared database values."""

CURRENCY = "PKR"
MINOR_PER_MAJOR = 100

BILL_CATEGORIES = (
    "warehouse_rent",
    "electricity",
    "gas",
    "water",
    "salaries",
    "maintenance",
    "other",
)

TRANSACTION_TYPES = ("income", "expense")

INVOICE_UNPAID = "Unpaid"
INVOICE_PARTIAL = "Partial"
INVOICE_PAID = "Paid"
INVOICE_OVERDUE = "Overdue"

BILL_PENDING = "Pending"
BILL_PARTIAL = "Partial"
BILL_PAID = "Paid"
BILL_OVERDUE = "Overdue"
