"""Application entry point."""

import streamlit as st

from ai.monitoring import ensure_started
from config.settings import APP_NAME, APP_VERSION
from database.initialization import initialize_database
from ui.navigation import render_sidebar
from ui.pages import PAGES
from ui.styles import apply_theme


def main() -> None:
    """Start the workspace and show the selected page."""
    st.set_page_config(
        page_title="SmartFinance",
        layout="wide",
        initial_sidebar_state="expanded",
        menu_items={"About": f"{APP_NAME}\n\nVersion {APP_VERSION}"},
    )
    apply_theme()
    try:
        initialize_database()
    except Exception as exc:
        st.error(f"The database could not be prepared. {exc}")
        return
    ensure_started()
    page_id = render_sidebar()
    PAGES.get(page_id, PAGES["overview"])()


if __name__ == "__main__":
    main()
