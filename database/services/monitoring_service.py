"""Settings and check status for the financial monitoring agent."""

from pathlib import Path

from database.repositories.monitoring_repository import (
    DEFAULT_INTERVAL_SECONDS,
    get_settings,
    get_state,
    list_alerts,
    record_failure,
    record_success,
    save_settings,
)


def get_monitoring_settings(*, db_path: Path | None = None) -> dict:
    """Return monitoring settings. Missing cash stays missing."""
    return get_settings(db_path=db_path)


def save_monitoring_settings(
    *,
    minimum_cash: int | None,
    upcoming_bill_days: int,
    invoice_overdue_days: int,
    db_path: Path | None = None,
) -> dict:
    """Validate and store monitoring settings."""
    return save_settings(
        minimum_cash=minimum_cash,
        upcoming_bill_days=upcoming_bill_days,
        invoice_overdue_days=invoice_overdue_days,
        db_path=db_path,
    )


def list_monitoring_alerts(*, status: str | None = None, db_path: Path | None = None) -> list[dict]:
    """Return stored alerts. Pass status='active' or status='resolved' to filter."""
    alerts = list_alerts(status=status, db_path=db_path)
    return [alert for alert in alerts if alert["severity"] == "critical"]


def monitoring_state(*, db_path: Path | None = None) -> dict:
    """Return the last successful check and the last error."""
    return get_state(db_path=db_path)


def remember_success(checked_at: str, *, interval_seconds: int = DEFAULT_INTERVAL_SECONDS, db_path: Path | None = None) -> None:
    """Store a successful check time."""
    record_success(checked_at, interval_seconds=interval_seconds, db_path=db_path)


def remember_failure(message: str, checked_at: str, *, db_path: Path | None = None) -> None:
    """Store a check failure without removing the last success."""
    record_failure(message, checked_at, db_path=db_path)
