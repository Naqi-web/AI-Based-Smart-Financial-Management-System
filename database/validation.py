"""Input checks shared by repositories."""

from datetime import date
import re

from database.errors import ValidationError

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def require_text(value: str, field: str, *, required: bool = True, max_length: int = 200) -> str:
    """Return a stripped string, or reject a missing or oversized value."""
    if value is None:
        text = ""
    else:
        text = str(value).strip()
    if required and not text:
        raise ValidationError(f"{field} is required.")
    if len(text) > max_length:
        raise ValidationError(f"{field} must be {max_length} characters or fewer.")
    return text


def require_email(value: str) -> str:
    """Return a trimmed email, or reject a value that does not look like an address."""
    text = require_text(value, "Email", required=False)
    if text and _EMAIL_PATTERN.fullmatch(text) is None:
        raise ValidationError("Enter an email address like name@example.com.")
    return text


def require_minor_amount(value: int, *, allow_zero: bool = False) -> int:
    """Return a paisa amount, rejecting floats, booleans, and negative values."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError("Amount must be a whole number of paisa.")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValidationError("Amount must be greater than zero.")
    return value


def require_date(value: str, field: str = "Date") -> str:
    """Return a YYYY-MM-DD date string."""
    text = require_text(value, field, max_length=10)
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"{field} must use the YYYY-MM-DD format.") from exc
    if parsed.isoformat() != text:
        raise ValidationError(f"{field} must use the YYYY-MM-DD format.")
    return text


def require_date_order(issue_date: str, due_date: str) -> None:
    """Reject a due date that falls before the issue date."""
    if due_date < issue_date:
        raise ValidationError("Due date cannot be earlier than the issue date.")


def require_choice(value: str, choices: tuple[str, ...], field: str) -> str:
    """Return a value that belongs to a fixed set."""
    text = require_text(value, field, max_length=40)
    if text not in choices:
        allowed = ", ".join(choices)
        raise ValidationError(f"{field} must be one of: {allowed}.")
    return text


def like_contains(query: str) -> str:
    """Build a LIKE pattern that treats % and _ in the query as plain text."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
