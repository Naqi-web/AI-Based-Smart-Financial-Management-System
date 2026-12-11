"""AI Insights: monitoring (CLO 1), UCS (CLO 2), risk (CLO 3), KNN (CLO 4), assistant (CLO 5)."""

import html
from datetime import date, datetime, timedelta

import streamlit as st

from database.repositories.monitoring_repository import DEFAULT_INTERVAL_SECONDS
from database.services.monitoring_service import (
    get_monitoring_settings,
    list_monitoring_alerts,
    monitoring_state,
)
from ai.monitoring.worker import execute_check, is_running
from ui.components import data_table, page_header, pill_tabs, section_header
from ui.feedback import save, show_flash
from ui.formatting import money
from ui.monitoring_form import render_monitoring_settings
from database.services.catalog import list_bill_views
from ui.assistant_panel import render_assistant_panel
from ui.optimizer_panel import render_bill_optimizer
from ui.prediction_panel import render_prediction_panel
from ui.risk_panel import render_risk_panel
from ui.sample_data import INSIGHTS

_ACTIVE_COLUMNS = [
    {"key": "title", "label": "Alert", "wrap": "true"},
    {"key": "status", "label": "Status", "kind": "badge"},
    {"key": "details", "label": "Details", "wrap": "true"},
    {"key": "action", "label": "Recommended action", "wrap": "true"},
    {"key": "detected", "label": "Detected", "wrap": "true"},
]

_HISTORY_COLUMNS = [
    {"key": "title", "label": "Alert", "wrap": "true"},
    {"key": "status", "label": "Status", "kind": "badge"},
    {"key": "details", "label": "Details", "wrap": "true"},
    {"key": "action", "label": "Recommended action", "wrap": "true"},
    {"key": "resolved", "label": "Resolved", "wrap": "true"},
]


def render() -> None:
    """Render AI Insights with every tool in a tab bar at the top."""
    show_flash()
    valid = {item["id"] for item in INSIGHTS}
    if st.session_state.get("insights_tab") not in valid:
        st.session_state["insights_tab"] = INSIGHTS[0]["id"]
    on_alerts = st.session_state["insights_tab"] == "alerts"
    clicked = page_header(
        "AI Insights",
        "Monitoring alerts, bill optimization, risk detection, payment prediction, and the financial assistant.",
        icon="insights",
        action_label="Run Agent Now" if on_alerts else None,
        action_icon=":material/play_arrow:",
        action_key="run_agent_now",
        action_weight=1.7,
    )
    if clicked:
        _run_now()
    selected = pill_tabs(
        [(item["id"], item["tab"], item["icon"]) for item in INSIGHTS],
        key="insights_tab",
    )
    _TAB_RENDERERS[selected]()


def _render_alerts() -> None:
    settings, settings_error = save(get_monitoring_settings)
    state, state_error = save(monitoring_state)
    if settings_error or state_error:
        st.error(settings_error or state_error)
        return

    with st.container(key="monitor"):
        st.markdown(_status_card(is_running(), state, settings), unsafe_allow_html=True)
        render_monitoring_settings(in_expander=True)
        _alert_table(
            "Critical alerts",
            "Active critical alerts. Informational notes are not shown.",
            "notification_important",
            "active",
            _ACTIVE_COLUMNS,
            empty_title="No active critical alerts",
            empty_message="The agent has nothing critical to report.",
        )
        _due_soon(settings)
        _alert_table(
            "Alert history",
            "Resolved alerts stay here. A condition that returns opens a new active alert.",
            "history",
            "resolved",
            _HISTORY_COLUMNS,
            empty_title="No resolved alerts yet",
            empty_message="Alerts that the agent closes will be listed here.",
        )


def _run_now() -> None:
    outcome = execute_check()
    if not outcome["ok"]:
        st.error(outcome["error"])
        return
    st.session_state["flash"] = "The agent finished a check."
    st.rerun()


def _alerts(status: str) -> list[dict]:
    rows, error = save(lambda: list_monitoring_alerts(status=status))
    if error:
        st.error(error)
        return []
    return rows or []


def _alert_table(
    title: str,
    description: str,
    icon: str,
    status: str,
    columns: list[dict[str, str]],
    *,
    empty_title: str,
    empty_message: str,
) -> None:
    section_header(title, description, icon=icon)
    data_table(
        [_alert_values(alert) for alert in _alerts(status)],
        columns,
        empty_title=empty_title,
        empty_message=empty_message,
    )


def _alert_values(alert: dict) -> dict[str, str]:
    return {
        "title": alert["title"],
        "status": "Active" if alert["status"] == "active" else "Resolved",
        "details": alert["description"],
        "action": alert["recommendation"],
        "detected": _when(alert["detected_at"]),
        "resolved": _when(alert.get("resolved_at")),
    }


_TAB_RENDERERS = {
    "alerts": _render_alerts,
    "ucs": render_bill_optimizer,
    "risk": render_risk_panel,
    "knn": render_prediction_panel,
    "assistant": render_assistant_panel,
}


def _due_soon(settings: dict) -> None:
    """Plain reminders for unpaid bills due inside the watch window (not stored as alerts)."""
    days = int(settings["upcoming_bill_days"])
    today = date.today()
    end = (today + timedelta(days=days)).isoformat()
    bills, error = save(lambda: list_bill_views(as_of=today.isoformat()))
    if error:
        st.error(error)
        return
    due = [
        bill
        for bill in bills or []
        if int(bill["outstanding"]) > 0 and today.isoformat() <= bill["due_date"] <= end
    ]
    due.sort(key=lambda bill: (bill["due_date"], bill["bill_number"]))
    section_header(
        "Bill reminders",
        f"Unpaid bills due today or within the next {days} days. These are reminders, not critical alerts.",
        icon="event_upcoming",
    )
    data_table(
        [
            {
                "bill": bill["bill_number"],
                "vendor": bill["vendor_name"],
                "status": "Due soon",
                "outstanding": money(int(bill["outstanding"])),
                "due": _due_text(bill["due_date"], today),
            }
            for bill in due
        ],
        [
            {"key": "bill", "label": "Bill"},
            {"key": "vendor", "label": "Vendor"},
            {"key": "status", "label": "Reminder", "kind": "badge"},
            {"key": "outstanding", "label": "Outstanding", "kind": "amount"},
            {"key": "due", "label": "Due"},
        ],
        empty_title="Nothing due soon",
        empty_message=f"No unpaid bill is due in the next {days} days.",
    )


def _due_text(value: str, today: date) -> str:
    gap = (date.fromisoformat(value) - today).days
    if gap == 0:
        return f"{value} (today)"
    return f"{value} (in {gap} day{'s' if gap != 1 else ''})"


def _status_card(running: bool, state: dict, settings: dict) -> str:
    label = "Running" if running else "Stopped"
    tone = "plus" if running else "minus"
    if running:
        detail = f"Checking every {int(state['interval_seconds'])} seconds while this application is open."
    else:
        detail = (
            "The monitoring worker is not running in this application process. "
            f"When it is running, it checks every {DEFAULT_INTERVAL_SECONDS} seconds."
        )
    checked = _when(state["last_success_at"])
    problem = ""
    if state["last_error"]:
        problem = (
            f"<p class='sf-monitor-problem'>{html.escape(state['last_error'])} "
            f"({html.escape(_when(state['last_error_at']))})</p>"
        )
    cash = (
        "Minimum cash is not set."
        if settings["minimum_cash"] is None
        else f"Minimum cash is {money(settings['minimum_cash'])}."
    )
    return (
        "<section class='sf-monitor-status'>"
        "<div class='sf-monitor-status-lead'>"
        "<div class='sf-dash-kicker'>"
        "<span class='sf-dash-icon material-symbols-rounded'>monitor_heart</span>"
        "Agent status</div>"
        f"<div class='sf-dash-cash-value sf-dash-amount-{tone}'>{html.escape(label)}</div>"
        "</div>"
        "<div class='sf-monitor-status-copy'>"
        f"<p class='sf-dash-formula'>{html.escape(detail)}</p>"
        f"<p class='sf-dash-formula'>Last successful check: {html.escape(checked)}. {html.escape(cash)}</p>"
        f"{problem}"
        "</div></section>"
    )


def _when(value: str | None) -> str:
    if not value:
        return "not yet"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return str(value)
    clock = "UTC" if parsed.utcoffset() is not None else "local"
    return f"{parsed.day} {parsed.strftime('%b %Y, %H:%M')} {clock}"
