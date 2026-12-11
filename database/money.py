"""Convert between displayed currency amounts and integer minor units.

PKR 1,500.00 is stored as 150000 paisa. Callers that talk to the database
should pass minor units. Use these helpers at the boundary with the interface.
"""

from decimal import Decimal, InvalidOperation

from database.constants import MINOR_PER_MAJOR
from database.errors import ValidationError


def to_minor_units(amount: str | Decimal) -> int:
    """Convert a major-unit amount such as '1500.00' into paisa."""
    if isinstance(amount, float) or isinstance(amount, bool):
        raise ValidationError("Money amounts must be decimal strings, not floating-point numbers.")
    try:
        value = amount if isinstance(amount, Decimal) else Decimal(str(amount).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError("Money amount is not a valid number.") from exc
    if value < 0:
        raise ValidationError("Money amount cannot be negative.")
    minor = value * MINOR_PER_MAJOR
    if minor != minor.to_integral_value():
        raise ValidationError("Money amount cannot have more than two decimal places.")
    return int(minor)


def from_minor_units(minor: int) -> Decimal:
    """Convert paisa into a major-unit decimal with two places."""
    if isinstance(minor, bool) or not isinstance(minor, int):
        raise ValidationError("Minor units must be a whole number of paisa.")
    return (Decimal(minor) / Decimal(MINOR_PER_MAJOR)).quantize(Decimal("0.01"))


def format_pkr(minor: int) -> str:
    """Format paisa as a PKR display string."""
    return f"PKR {from_minor_units(minor):,.2f}"
