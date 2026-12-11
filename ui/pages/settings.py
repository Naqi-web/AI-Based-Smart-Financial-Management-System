"""Settings. The business profile is stored. Display preferences are not."""

import html

import streamlit as st

from config.settings import APP_NAME, APP_VERSION
from database.repositories.business_repository import create_profile, get_profile, update_profile
from database.demo_data import load_demo_data
from database.services.data_reset import clear_financial_data
from database.services.export import export_zip
from ui.components import page_header, pill_tabs, placeholder_notice, section_header
from ui.feedback import remember_success, save, show_flash
from ui.formatting import major_text, parse_amount
from ui.monitoring_form import render_monitoring_settings

_PREFERENCES_NOT_SAVED = "These display preferences are not saved."


def render() -> None:
    """Render settings and the stored business profile."""
    show_flash()
    page_header(
        "Settings",
        "The business profile is stored locally. Currency is PKR.",
        icon="settings",
    )

    profile, error = save(get_profile)
    if error:
        st.error(error)
        return

    selected = pill_tabs(
        [
            ("profile", "Profile", ":material/store:"),
            ("preferences", "Preferences", ":material/tune:"),
            ("monitoring", "Monitoring", ":material/monitor_heart:"),
            ("data", "Data", ":material/database:"),
        ],
        key="settings_tab",
    )
    if selected == "profile":
        with st.container(border=True):
            section_header(
                "Business Profile",
                "The opening balance is cash already on hand. It is not recorded as income.",
                icon="store",
            )
            _profile_form(profile)
    elif selected == "preferences":
        pref_col, currency_col = st.columns(2, gap="medium")
        with currency_col:
            with st.container(border=True):
                section_header("Currency", "Amounts in this version are stored in PKR paisa.", icon="payments")
                st.text_input("Currency", value="PKR — Pakistani Rupee", disabled=True)
                if st.button("Save currency", key="save_currency", icon=":material/lock:", width="content"):
                    placeholder_notice("PKR is already the stored currency. No change was made.")
        with pref_col:
            with st.container(border=True):
                section_header("Application Preferences", "These choices are not stored.", icon="tune")
                choice_col, display_col = st.columns(2)
                with choice_col:
                    st.selectbox("Date format", ["YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY"])
                with display_col:
                    st.selectbox("Number display", ["1,234.00", "1.234,00"])
                st.markdown(
                    "<p class='sf-meta'><span>Application</span>"
                    f"{html.escape(APP_NAME)}</p>"
                    "<p class='sf-meta'><span>Version</span>"
                    f"{html.escape(APP_VERSION)}</p>",
                    unsafe_allow_html=True,
                )
                if st.button("Save preferences", key="save_preferences", icon=":material/save:", width="content"):
                    placeholder_notice(_PREFERENCES_NOT_SAVED)
    elif selected == "monitoring":
        with st.container(border=True):
            section_header(
                "Monitoring Agent",
                "These fields are the stored monitoring settings. Cash is not assumed when this is blank.",
                icon="monitor_heart",
            )
            render_monitoring_settings()
    else:
        with st.container(border=True):
            section_header(
                "Data Management",
                "Clearing removes financial records. The business profile and database structure stay.",
                icon="database",
            )
            data, export_error = save(export_zip)
            if export_error:
                st.error(export_error)
            else:
                st.download_button(
                    "Export data (CSV files in a ZIP)",
                    data=data,
                    file_name="smartfinance-export.zip",
                    mime="application/zip",
                    key="export_data",
                    icon=":material/download:",
                    width="stretch",
                )
            if st.button("Load demo data", key="load_demo_data", icon=":material/science:", width="stretch",
                         help="Adds fictional customers, invoices, bills, and transactions. Only works on an empty workspace."):
                _result, demo_error = save(load_demo_data)
                if demo_error:
                    st.error(demo_error)
                else:
                    remember_success("Fictional demo records were added.")
                    st.rerun()
            if st.button("Clear All Financial Data", icon=":material/delete_forever:", key="clear_financial_data", width="stretch"):
                confirm_clear_financial_data()


@st.dialog("Clear all financial data")
def confirm_clear_financial_data() -> None:
    st.warning(
        "This permanently removes customers, invoices, bills, payments, and transactions. "
        "The business profile and the database structure stay. This cannot be undone."
    )
    if st.button("Permanently clear financial data", type="primary", key="confirm_clear_financial_data"):
        _result, error = save(clear_financial_data)
        if error:
            st.error(error)
            return
        remember_success("Financial records were cleared. The business profile was kept.")
        st.rerun()


def _profile_form(profile: dict | None) -> None:
    generation = st.session_state.get("profile_form_generation", 0)
    with st.form(f"business_profile_{generation}"):
        name_col, owner_col = st.columns(2)
        with name_col:
            business_name = st.text_input("Business name", value="" if profile is None else profile["business_name"])
            phone = st.text_input("Phone", value="" if profile is None else profile["phone"])
        with owner_col:
            owner_name = st.text_input("Owner name", value="" if profile is None else profile["owner_name"])
            email = st.text_input("Email", value="" if profile is None else profile["email"])
        address = st.text_area("Address", value="" if profile is None else profile["address"])
        opening = st.text_input(
            "Opening balance (PKR)",
            value="0.00" if profile is None else major_text(profile["opening_balance"]),
        )
        submitted = st.form_submit_button("Save profile", type="primary", icon=":material/save:")
    if not submitted:
        return
    try:
        opening_balance = parse_amount(opening)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the opening balance in PKR, such as 100000.00.")
        return
    if profile is None:
        _saved, error = save(
            lambda: create_profile(
                business_name=business_name,
                owner_name=owner_name,
                phone=phone,
                email=email,
                address=address,
                opening_balance=opening_balance,
            )
        )
    else:
        _saved, error = save(
            lambda: update_profile(
                business_name=business_name,
                owner_name=owner_name,
                phone=phone,
                email=email,
                address=address,
                opening_balance=opening_balance,
            )
        )
    if error:
        st.error(error)
        return
    st.session_state.profile_form_generation = generation + 1
    remember_success("Business profile saved.")
    st.rerun()
