"""Success and error feedback that follows the database result."""

import streamlit as st

from database.errors import DatabaseError


def show_flash() -> None:
    """Show a success message stored by the previous completed action."""
    message = st.session_state.pop("flash", None)
    if message:
        st.success(message)


def remember_success(message: str) -> None:
    """Store a success message to show after the page refreshes."""
    st.session_state.flash = message


def save(action):
    """Run a database action and return `(result, error_message)`."""
    try:
        return action(), None
    except DatabaseError as exc:
        return None, str(exc)
    except Exception:
        return None, "The change could not be saved. Nothing was changed."
