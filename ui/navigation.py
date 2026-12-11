"""Sidebar navigation."""

import html

import streamlit as st

from config.settings import APP_VERSION
from ui.pages.settings import confirm_clear_financial_data

NAV_ITEMS = [
    ("overview", "Overview", ":material/space_dashboard:"),
    ("transactions", "Transactions", ":material/receipt_long:"),
    ("customers", "Customers", ":material/group:"),
    ("bills", "Bills & Payments", ":material/request_quote:"),
    ("insights", "AI Insights", ":material/insights:"),
    ("reports", "Reports", ":material/description:"),
    ("settings", "Settings", ":material/settings:"),
]


def render_sidebar() -> str:
    """Render the persistent sidebar and return the selected page id."""
    if "active_page" not in st.session_state:
        st.session_state.active_page = "overview"

    with st.sidebar:
        st.markdown(
            "<div class='sf-brand'>"
            "<div class='sf-mark'>SF</div>"
            "<div>"
            "<div class='sf-brand-name'>SmartFinance</div>"
            "<div class='sf-brand-sub'>Local finance workspace</div>"
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        for page_id, label, icon in NAV_ITEMS:
            selected = st.session_state.active_page == page_id
            st.button(
                label,
                key=f"nav_{page_id}",
                icon=icon,
                type="primary" if selected else "secondary",
                width="stretch",
                on_click=_choose_page,
                args=(page_id,),
            )
        st.markdown(
            "<div class='sf-side-note'>Temporary. Clears customers, invoices, bills, payments, and transactions.</div>",
            unsafe_allow_html=True,
        )
        if st.button("Temporary reset", key="temporary_reset", icon=":material/restart_alt:", width="stretch"):
            confirm_clear_financial_data()
        st.markdown(
            f"<div class='sf-side-footer'>Version {html.escape(APP_VERSION)}</div>",
            unsafe_allow_html=True,
        )

    return st.session_state.active_page


def _choose_page(page_id: str) -> None:
    st.session_state.active_page = page_id
