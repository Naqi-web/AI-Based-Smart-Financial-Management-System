"""CLO 1 monitoring agent. These tests use the temporary database only."""

from datetime import date
from pathlib import Path
import threading
import time

import pytest

from database.errors import DatabaseError, ValidationError
from database.money import to_minor_units
from database.repositories.bill_repository import create_bill
from database.repositories.business_repository import create_profile
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice
from database.repositories.monitoring_repository import DEFAULT_INTERVAL_SECONDS
from database.services.financial_service import (
    add_manual_income,
    calculate_cash_flow_summary,
    record_bill_payment,
    record_customer_payment,
)
from database.services.monitoring_service import (
    get_monitoring_settings,
    list_monitoring_alerts,
    monitoring_state,
    save_monitoring_settings,
)
from ai.monitoring.alert_manager import reconcile
from ai.monitoring.financial_monitor import run_check
from ai.monitoring.monitoring_rules import Finding
from ai.monitoring.worker import (
    WORKER_NAME,
    current_interval,
    ensure_started,
    execute_check,
    is_running,
    stop_worker,
)

AS_OF = date(2026, 12, 7)
FIRST_CHECK = "2026-12-07T08:00:00+00:00"
SECOND_CHECK = "2026-12-07T09:00:00+00:00"


@pytest.fixture(autouse=True)
def _stop_background_monitor():
    yield
    stop_worker()


def test_low_cash_detection(ready_db: Path) -> None:
    _open(ready_db, "10000.00")
    _settings(ready_db, "15000.00")
    result = _check(ready_db)
    alert = _only(ready_db, "low_cash")
    assert result["cash_threshold_configured"] is True
    assert alert["details"]["available"] == to_minor_units("10000.00")
    assert alert["details"]["minimum"] == to_minor_units("15000.00")
    assert alert["details"]["difference"] == to_minor_units("5000.00")
    assert "PKR 5,000.00 short" in alert["description"]
    assert alert["recommendation"]
    assert alert["severity"] == "critical"


def test_custom_cash_threshold_can_clear_the_alert(ready_db: Path) -> None:
    _open(ready_db, "10000.00")
    _settings(ready_db, "5000.00")
    _check(ready_db)
    assert _active_types(ready_db) == set()
    _settings(ready_db, "20000.00")
    _check(ready_db)
    assert _active_types(ready_db) == {"low_cash"}


def test_missing_cash_threshold_does_not_assume_one(ready_db: Path) -> None:
    _open(ready_db, "0.00")
    result = _check(ready_db)
    stored = get_monitoring_settings(db_path=ready_db)
    assert result["cash_threshold_configured"] is False
    assert stored["minimum_cash"] is None
    assert stored["upcoming_bill_days"] == 3
    assert stored["invoice_overdue_days"] == 30
    assert stored["updated_at"] is None
    assert "low_cash" not in _active_types(ready_db)


def test_upcoming_bill_shortage(ready_db: Path) -> None:
    _open(ready_db, "10000.00")
    _settings(ready_db, "1000.00")
    _bill(ready_db, "BILL-SOON", "15000.00", "2026-12-09")
    _check(ready_db)
    alert = _only(ready_db, "upcoming_bill_shortage")
    assert alert["details"]["upcoming_total"] == to_minor_units("15000.00")
    assert alert["details"]["available"] == to_minor_units("10000.00")
    assert alert["details"]["shortage"] == to_minor_units("5000.00")
    assert alert["details"]["bills"][0]["bill_number"] == "BILL-SOON"
    assert "BILL-SOON" in alert["description"]
    assert "later_bill_shortage" not in _active_types(ready_db)


def test_partially_paid_upcoming_bill_uses_the_remaining_balance(ready_db: Path) -> None:
    _open(ready_db, "5000.00")
    _settings(ready_db, "1000.00")
    bill = _bill(ready_db, "BILL-PART", "8000.00", "2026-12-09")
    record_bill_payment(
        bill_id=bill["id"],
        amount=to_minor_units("2000.00"),
        payment_date="2026-12-05",
        db_path=ready_db,
    )
    _check(ready_db)
    alert = _only(ready_db, "upcoming_bill_shortage")
    assert alert["details"]["bills"][0]["outstanding"] == to_minor_units("6000.00")
    assert alert["details"]["available"] == to_minor_units("3000.00")
    assert alert["details"]["shortage"] == to_minor_units("3000.00")
    assert "PKR 8,000.00" not in alert["description"]


def test_overdue_bill_alert(ready_db: Path) -> None:
    _open(ready_db, "50000.00")
    _settings(ready_db, "1000.00")
    _bill(ready_db, "BILL-LATE", "4000.00", "2026-12-06")
    _check(ready_db)
    alert = _only(ready_db, "overdue_bill")
    assert alert["details"]["days_overdue"] == 1
    assert alert["details"]["outstanding"] == to_minor_units("4000.00")
    assert alert["details"]["due_date"] == "2026-12-06"
    assert alert["subject_label"] == "BILL-LATE"


def test_bill_due_today_is_not_overdue(ready_db: Path) -> None:
    _open(ready_db, "50000.00")
    _settings(ready_db, "1000.00")
    _bill(ready_db, "BILL-TODAY", "4000.00", "2026-12-07")
    _check(ready_db)
    assert "overdue_bill" not in _active_types(ready_db)
    assert _active_types(ready_db) == set()


def test_seriously_overdue_invoice_and_the_exact_threshold(ready_db: Path) -> None:
    _open(ready_db, "20000.00")
    _settings(ready_db, "1000.00", overdue_days=30)
    _invoice(ready_db, "INV-EDGE", "9000.00", "2026-11-07", "Edge Customer")
    _check(ready_db)
    assert _active_types(ready_db) == set()
    _invoice(ready_db, "INV-LATE", "9000.00", "2026-11-06", "Late Customer")
    _check(ready_db)
    alert = _only(ready_db, "overdue_invoice")
    assert alert["details"]["days_overdue"] == 31
    assert alert["details"]["customer_name"] == "Late Customer"
    assert alert["details"]["invoice_number"] == "INV-LATE"
    assert alert["details"]["due_date"] == "2026-11-06"


def test_partially_paid_overdue_invoice_reports_the_remainder(ready_db: Path) -> None:
    _open(ready_db, "20000.00")
    _settings(ready_db, "1000.00")
    invoice = _invoice(ready_db, "INV-PART", "15000.00", "2026-11-06", "Hana Iqbal")
    record_customer_payment(
        invoice_id=invoice["id"],
        amount=to_minor_units("5000.00"),
        payment_date="2026-11-20",
        db_path=ready_db,
    )
    _check(ready_db)
    alert = _only(ready_db, "overdue_invoice")
    assert alert["details"]["outstanding"] == to_minor_units("10000.00")
    assert "PKR 10,000.00" in alert["description"]
    assert "PKR 15,000.00" not in alert["description"]


def test_healthy_finances_raise_no_alert(ready_db: Path) -> None:
    _open(ready_db, "50000.00")
    _settings(ready_db, "10000.00")
    _bill(ready_db, "BILL-LATER", "1000.00", "2026-12-27")
    _invoice(ready_db, "INV-OPEN", "2000.00", "2026-12-20", "Current Customer")
    _check(ready_db)
    assert list_monitoring_alerts(db_path=ready_db) == []


def test_only_critical_findings_are_stored(ready_db: Path) -> None:
    warning = Finding(
        fingerprint="note",
        alert_type="note",
        severity="warning",
        title="A low priority note",
        description="This should not be stored.",
        recommendation="Ignore it.",
        subject_type="cash",
        subject_id=None,
        subject_label="Note",
        details={},
    )
    outcome = reconcile([warning], FIRST_CHECK, db_path=ready_db)
    assert outcome["ignored"] == 1
    assert outcome["created"] == 0
    assert list_monitoring_alerts(db_path=ready_db) == []


def test_repeated_checks_do_not_duplicate_an_active_alert(ready_db: Path) -> None:
    _open(ready_db, "1000.00")
    _settings(ready_db, "5000.00")
    _check(ready_db, FIRST_CHECK)
    _check(ready_db, SECOND_CHECK)
    active = list_monitoring_alerts(status="active", db_path=ready_db)
    assert len(active) == 1
    assert active[0]["detected_at"] == FIRST_CHECK
    assert active[0]["last_checked_at"] == SECOND_CHECK


def test_an_active_alert_is_updated_when_the_figures_change(ready_db: Path) -> None:
    _open(ready_db, "1000.00")
    _settings(ready_db, "5000.00")
    _check(ready_db, FIRST_CHECK)
    add_manual_income(
        category="sales",
        amount=to_minor_units("500.00"),
        transaction_date="2026-12-07",
        description="Counter sales",
        db_path=ready_db,
    )
    _check(ready_db, SECOND_CHECK)
    active = list_monitoring_alerts(status="active", db_path=ready_db)
    assert len(active) == 1
    assert active[0]["detected_at"] == FIRST_CHECK
    assert active[0]["details"]["available"] == to_minor_units("1500.00")
    assert active[0]["details"]["difference"] == to_minor_units("3500.00")
    assert "PKR 1,500.00" in active[0]["description"]


def test_resolved_alerts_stay_in_history_and_can_return(ready_db: Path) -> None:
    _open(ready_db, "1000.00")
    _settings(ready_db, "5000.00")
    _check(ready_db, FIRST_CHECK)
    original = _only(ready_db, "low_cash")
    add_manual_income(
        category="sales",
        amount=to_minor_units("5000.00"),
        transaction_date="2026-12-07",
        description="Large receipt",
        db_path=ready_db,
    )
    _check(ready_db, SECOND_CHECK)
    assert list_monitoring_alerts(status="active", db_path=ready_db) == []
    history = list_monitoring_alerts(status="resolved", db_path=ready_db)
    assert len(history) == 1
    assert history[0]["id"] == original["id"]
    assert history[0]["resolved_at"] == SECOND_CHECK
    assert history[0]["description"] == original["description"]
    _settings(ready_db, "20000.00")
    _check(ready_db, "2026-12-07T10:00:00+00:00")
    again = _only(ready_db, "low_cash")
    assert again["id"] != original["id"]
    assert len(list_monitoring_alerts(status="resolved", db_path=ready_db)) == 1


def test_later_bills_alert_is_separate_from_the_upcoming_window(ready_db: Path) -> None:
    _open(ready_db, "10000.00")
    _settings(ready_db, "1000.00", window_days=3)
    _bill(ready_db, "BILL-NEAR", "2000.00", "2026-12-08")
    _bill(ready_db, "BILL-FAR", "20000.00", "2026-12-27")
    _check(ready_db)
    alert = _only(ready_db, "later_bill_shortage")
    assert alert["details"]["later_total"] == to_minor_units("20000.00")
    assert alert["details"]["shortage"] == to_minor_units("12000.00")
    assert "BILL-FAR" in alert["description"]


def test_worker_starts_once_on_its_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_execute_check(*args, **kwargs):
        calls.append(time.monotonic())
        return {"ok": True}

    monkeypatch.setattr("ai.monitoring.worker.execute_check", fake_execute_check)
    assert DEFAULT_INTERVAL_SECONDS == 60
    assert current_interval() == 60
    assert is_running() is False
    first = ensure_started(interval=0.05)
    second = ensure_started(interval=30)
    deadline = time.time() + 2
    while len(calls) < 2 and time.time() < deadline:
        time.sleep(0.02)
    alive = [thread for thread in threading.enumerate() if thread.name == WORKER_NAME and thread.is_alive()]
    assert first is second
    assert first.daemon is True
    assert len(alive) == 1
    assert current_interval() == 0.05
    assert len(calls) >= 2
    stop_worker()
    assert is_running() is False


def test_manual_check_records_success(ready_db: Path) -> None:
    _open(ready_db, "1000.00")
    _settings(ready_db, "5000.00")
    outcome = execute_check(as_of=AS_OF, db_path=ready_db)
    assert outcome["ok"] is True
    state = monitoring_state(db_path=ready_db)
    assert state["last_success_at"] == outcome["result"]["checked_at"]
    assert state["last_error"] == ""
    assert state["interval_seconds"] == 60
    assert _active_types(ready_db) == {"low_cash"}


def test_empty_database_has_no_critical_alerts(ready_db: Path) -> None:
    result = _check(ready_db)
    assert result["available_balance"] == 0
    assert result["findings"] == []
    assert list_monitoring_alerts(db_path=ready_db) == []


def test_database_failure_is_reported_and_a_later_check_can_succeed(
    ready_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(*args, **kwargs):
        raise DatabaseError("database is locked")

    monkeypatch.setattr("ai.monitoring.financial_monitor.calculate_cash_flow_summary", locked)
    failed = execute_check(as_of=AS_OF, db_path=ready_db)
    assert failed["ok"] is False
    assert failed["error"] == "database is locked"
    assert monitoring_state(db_path=ready_db)["last_error"] == "database is locked"
    monkeypatch.setattr(
        "ai.monitoring.financial_monitor.calculate_cash_flow_summary",
        calculate_cash_flow_summary,
    )
    recovered = execute_check(as_of=AS_OF, db_path=ready_db)
    assert recovered["ok"] is True
    assert monitoring_state(db_path=ready_db)["last_error"] == ""


def test_worker_continues_after_a_check_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    def flaky(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("disk")
        return {"ok": True}

    monkeypatch.setattr("ai.monitoring.worker.execute_check", flaky)
    ensure_started(interval=0.05)
    deadline = time.time() + 2
    while calls["count"] < 2 and time.time() < deadline:
        time.sleep(0.02)
    assert calls["count"] >= 2
    assert is_running() is True


def test_settings_reject_invalid_values(ready_db: Path) -> None:
    with pytest.raises(ValidationError):
        save_monitoring_settings(
            minimum_cash=-1,
            upcoming_bill_days=3,
            invoice_overdue_days=30,
            db_path=ready_db,
        )
    with pytest.raises(ValidationError):
        save_monitoring_settings(
            minimum_cash=None,
            upcoming_bill_days=-1,
            invoice_overdue_days=30,
            db_path=ready_db,
        )
    with pytest.raises(ValidationError):
        save_monitoring_settings(
            minimum_cash=None,
            upcoming_bill_days=3,
            invoice_overdue_days=0,
            db_path=ready_db,
        )
    assert get_monitoring_settings(db_path=ready_db)["updated_at"] is None


def _check(db_path: Path, checked_at: str = FIRST_CHECK) -> dict:
    return run_check(as_of=AS_OF, db_path=db_path, checked_at=checked_at)


def _open(db_path: Path, amount: str) -> None:
    create_profile(
        business_name="Northwind Studio",
        opening_balance=to_minor_units(amount),
        db_path=db_path,
    )


def _settings(
    db_path: Path,
    minimum: str | None,
    *,
    window_days: int = 3,
    overdue_days: int = 30,
) -> None:
    save_monitoring_settings(
        minimum_cash=None if minimum is None else to_minor_units(minimum),
        upcoming_bill_days=window_days,
        invoice_overdue_days=overdue_days,
        db_path=db_path,
    )


def _bill(db_path: Path, number: str, amount: str, due: str) -> dict:
    return create_bill(
        bill_number=number,
        vendor_name="City Power",
        category="electricity",
        total_amount=to_minor_units(amount),
        issue_date="2026-11-01",
        due_date=due,
        db_path=db_path,
    )


def _invoice(db_path: Path, number: str, amount: str, due: str, customer: str) -> dict:
    person = add_customer(name=customer, db_path=db_path)
    return create_invoice(
        customer_id=person["id"],
        invoice_number=number,
        total_amount=to_minor_units(amount),
        issue_date="2026-11-01",
        due_date=due,
        db_path=db_path,
    )


def _active_types(db_path: Path) -> set[str]:
    return {alert["alert_type"] for alert in list_monitoring_alerts(status="active", db_path=db_path)}


def _only(db_path: Path, alert_type: str) -> dict:
    matches = [
        alert
        for alert in list_monitoring_alerts(status="active", db_path=db_path)
        if alert["alert_type"] == alert_type
    ]
    assert len(matches) == 1
    return matches[0]
