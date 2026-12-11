"""Stored monitoring settings, check status, and alert history."""

from pathlib import Path
import json

from database.connection import IntegrityError, connect
from database.errors import ConflictError, ValidationError
from database.repositories._common import rows, utc_now
from database.validation import require_minor_amount

DEFAULT_UPCOMING_BILL_DAYS = 3
DEFAULT_INVOICE_OVERDUE_DAYS = 30
DEFAULT_INTERVAL_SECONDS = 60


def get_settings(*, db_path: Path | None = None) -> dict:
    """Return the saved settings, or the day defaults when cash is not set."""
    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM monitoring_settings WHERE id = 1"
        ).fetchone()
    if row is None:
        return _unset_settings()
    return _settings_dict(row)


def save_settings(
    *,
    minimum_cash: int | None,
    upcoming_bill_days: int,
    invoice_overdue_days: int,
    db_path: Path | None = None,
) -> dict:
    """Store the owner's monitoring settings. Cash may stay unset."""
    cash = _optional_cash(minimum_cash)
    window = _whole_days(upcoming_bill_days, "Upcoming bill window", 0, 365)
    overdue = _whole_days(invoice_overdue_days, "Customer invoice overdue period", 1, 3650)
    now = utc_now()
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO monitoring_settings (
                id, minimum_cash, upcoming_bill_days, invoice_overdue_days, updated_at
            ) VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                minimum_cash = excluded.minimum_cash,
                upcoming_bill_days = excluded.upcoming_bill_days,
                invoice_overdue_days = excluded.invoice_overdue_days,
                updated_at = excluded.updated_at
            """,
            (cash, window, overdue, now),
        )
    return get_settings(db_path=db_path)


def list_alerts(*, status: str | None = None, db_path: Path | None = None) -> list[dict]:
    """Return alerts, newest detection first."""
    with connect(db_path) as connection:
        if status is None:
            result = connection.execute(
                """
                SELECT * FROM monitoring_alerts
                ORDER BY detected_at DESC, id DESC
                """
            )
        else:
            result = connection.execute(
                """
                SELECT * FROM monitoring_alerts
                WHERE status = ?
                ORDER BY detected_at DESC, id DESC
                """,
                (status,),
            )
        return [_alert_dict(row) for row in rows(result)]


def active_alerts(connection) -> dict[str, dict]:
    """Return the one active alert for each fingerprint."""
    result = connection.execute(
        "SELECT * FROM monitoring_alerts WHERE status = 'active'"
    )
    return {row["fingerprint"]: _alert_dict(row) for row in rows(result)}


def insert_alert(connection, payload: dict) -> dict:
    """Insert one active alert. A second active copy of the same fingerprint is rejected."""
    try:
        cursor = connection.execute(
            """
            INSERT INTO monitoring_alerts (
                fingerprint, alert_type, severity, status, title, description,
                recommendation, subject_type, subject_id, subject_label, details_json,
                detected_at, last_checked_at, updated_at, resolved_at
            ) VALUES (?, ?, 'critical', 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                payload["fingerprint"],
                payload["alert_type"],
                payload["title"],
                payload["description"],
                payload["recommendation"],
                payload["subject_type"],
                payload["subject_id"],
                payload["subject_label"],
                payload["details_json"],
                payload["detected_at"],
                payload["last_checked_at"],
                payload["updated_at"],
            ),
        )
    except IntegrityError as exc:
        raise ConflictError("An active alert for this condition already exists.") from exc
    row = connection.execute(
        "SELECT * FROM monitoring_alerts WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return _alert_dict(row)


def update_active_alert(connection, alert_id: int, payload: dict) -> None:
    """Refresh an active alert without changing when it was first detected."""
    connection.execute(
        """
        UPDATE monitoring_alerts
        SET title = ?, description = ?, recommendation = ?, subject_type = ?,
            subject_id = ?, subject_label = ?, details_json = ?,
            last_checked_at = ?, updated_at = ?
        WHERE id = ? AND status = 'active'
        """,
        (
            payload["title"],
            payload["description"],
            payload["recommendation"],
            payload["subject_type"],
            payload["subject_id"],
            payload["subject_label"],
            payload["details_json"],
            payload["last_checked_at"],
            payload["updated_at"],
            alert_id,
        ),
    )


def resolve_alert(connection, alert_id: int, checked_at: str) -> None:
    """Mark an active alert resolved and keep the row."""
    connection.execute(
        """
        UPDATE monitoring_alerts
        SET status = 'resolved', resolved_at = ?, last_checked_at = ?, updated_at = ?
        WHERE id = ? AND status = 'active'
        """,
        (checked_at, checked_at, checked_at, alert_id),
    )


def get_state(*, db_path: Path | None = None) -> dict:
    """Return the last check status. An empty state means no check has finished."""
    with connect(db_path) as connection:
        row = connection.execute("SELECT * FROM monitoring_state WHERE id = 1").fetchone()
    if row is None:
        return {
            "last_success_at": None,
            "last_error": "",
            "last_error_at": None,
            "interval_seconds": DEFAULT_INTERVAL_SECONDS,
        }
    return {
        "last_success_at": row["last_success_at"],
        "last_error": row["last_error"] or "",
        "last_error_at": row["last_error_at"],
        "interval_seconds": int(row["interval_seconds"]),
    }


def record_success(checked_at: str, *, interval_seconds: int, db_path: Path | None = None) -> None:
    """Remember a finished check and clear the previous error."""
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO monitoring_state (
                id, last_success_at, last_error, last_error_at, interval_seconds
            ) VALUES (1, ?, '', NULL, ?)
            ON CONFLICT(id) DO UPDATE SET
                last_success_at = excluded.last_success_at,
                last_error = '',
                last_error_at = NULL,
                interval_seconds = excluded.interval_seconds
            """,
            (checked_at, interval_seconds),
        )


def record_failure(message: str, checked_at: str, *, db_path: Path | None = None) -> None:
    """Remember a failed check without erasing the last success."""
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO monitoring_state (
                id, last_success_at, last_error, last_error_at, interval_seconds
            ) VALUES (1, NULL, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                last_error = excluded.last_error,
                last_error_at = excluded.last_error_at
            """,
            (message, checked_at, DEFAULT_INTERVAL_SECONDS),
        )


def _unset_settings() -> dict:
    return {
        "minimum_cash": None,
        "upcoming_bill_days": DEFAULT_UPCOMING_BILL_DAYS,
        "invoice_overdue_days": DEFAULT_INVOICE_OVERDUE_DAYS,
        "updated_at": None,
    }


def _settings_dict(row) -> dict:
    cash = row["minimum_cash"]
    return {
        "minimum_cash": None if cash is None else int(cash),
        "upcoming_bill_days": int(row["upcoming_bill_days"]),
        "invoice_overdue_days": int(row["invoice_overdue_days"]),
        "updated_at": row["updated_at"],
    }


def _alert_dict(row: dict) -> dict:
    item = dict(row)
    item["details"] = json.loads(item.pop("details_json") or "{}")
    return item


def _optional_cash(value: int | None) -> int | None:
    if value is None:
        return None
    return require_minor_amount(value, allow_zero=True)


def _whole_days(value: int, field: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be a whole number of days.")
    if value < low or value > high:
        raise ValidationError(f"{field} must be between {low} and {high} days.")
    return value
