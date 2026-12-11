"""Rounded icon tabs, matching a segmented pill bar."""

import streamlit as st


def pill_tabs(options: list[tuple[str, str, str]], *, key: str) -> str:
    """Render one pill per option and return the selected id.

    Each option is ``(id, label, icon)``. The icon uses Streamlit's
    ``:material/name:`` syntax.
    """
    if key not in st.session_state:
        st.session_state[key] = options[0][0]
    with st.container(key=f"pillbar_{key}", horizontal=True, gap="small"):
        for option_id, label, icon in options:
            selected = st.session_state[key] == option_id
            st.button(
                label,
                key=f"{key}_{option_id}",
                icon=icon,
                type="primary" if selected else "secondary",
                width="content",
                on_click=_choose_pill,
                args=(key, option_id),
            )
    return st.session_state[key]


def _choose_pill(key: str, option_id: str) -> None:
    st.session_state[key] = option_id
