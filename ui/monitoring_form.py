"""Monitoring settings form shared by AI Insights and Settings."""

import streamlit as st

from database.errors import DatabaseError
from database.services.monitoring_service import get_monitoring_settings, save_monitoring_settings
from ai.monitoring.worker import execute_check
from ui.feedback import remember_success, save
from ui.formatting import major_text, parse_amount


def render_monitoring_settings(*, in_expander: bool = False) -> None:
    """Edit the cash threshold and the two day windows."""
    check_error = st.session_state.pop("monitor_check_error", None)
    if check_error:
        st.error(check_error)
    settings, error = save(get_monitoring_settings)
    if error:
        st.error(error)
        return
    if in_expander:
        with st.expander("Configuration", icon=":material/tune:"):
            _settings_fields(settings)
        return
    _settings_fields(settings)


def _settings_fields(settings: dict) -> None:
    generation = st.session_state.get("monitor_form_generation", 0)
    with st.form(f"monitor_settings_{generation}"):
        cash_col, window_col, overdue_col = st.columns(3)
        with cash_col:
            minimum_cash = st.text_input(
                "Minimum available cash (PKR)",
                value="" if settings["minimum_cash"] is None else major_text(settings["minimum_cash"]),
                placeholder="Not set",
                key=f"monitor_cash_{generation}",
            )
        with window_col:
            upcoming_days = st.number_input(
                "Upcoming bill window (days)",
                min_value=0,
                max_value=365,
                value=int(settings["upcoming_bill_days"]),
                step=1,
                key=f"monitor_window_{generation}",
            )
        with overdue_col:
            overdue_days = st.number_input(
                "Customer invoice critical overdue (days)",
                min_value=1,
                max_value=3650,
                value=int(settings["invoice_overdue_days"]),
                step=1,
                key=f"monitor_overdue_{generation}",
            )
        st.caption("Leave minimum cash blank to keep it unset.")
        submitted = st.form_submit_button(
            "Save monitoring settings",
            type="primary",
            icon=":material/save:",
        )
    if not submitted:
        return
    try:
        cash = None if not minimum_cash.strip() else parse_amount(minimum_cash)
        save_monitoring_settings(
            minimum_cash=cash,
            upcoming_bill_days=_whole_days(upcoming_days),
            invoice_overdue_days=_whole_days(overdue_days),
        )
        outcome = execute_check()
    except DatabaseError as exc:
        st.error(str(exc))
        return
    except Exception:
        st.error("The change could not be saved. Nothing was changed.")
        return
    st.session_state["monitor_form_generation"] = generation + 1
    if outcome["ok"]:
        remember_success("Monitoring settings were saved, and the agent completed a check.")
    else:
        remember_success("Monitoring settings were saved.")
        st.session_state["monitor_check_error"] = outcome["error"]
    st.rerun()


def _whole_days(value) -> int:
    if isinstance(value, bool):
        raise DatabaseError("Enter a whole number of days.")
    if isinstance(value, float):
        if not value.is_integer():
            raise DatabaseError("Enter a whole number of days.")
        return int(value)
    if not isinstance(value, int):
        raise DatabaseError("Enter a whole number of days.")
    return value
