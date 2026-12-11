"""Small form controls shared by the financial pages."""

import streamlit as st


def choice_select(
    label: str,
    options: tuple[tuple[str, str], ...] | list[tuple[str, str]],
    *,
    blank: str | None = None,
    selected: str | None = None,
    key: str | None = None,
) -> str:
    """Render a select box and return the stored value."""
    values = [value for value, _text in options]
    labels = {value: text for value, text in options}
    if blank is not None:
        values = ["", *values]
        labels[""] = blank
    index = values.index(selected) if selected in labels else 0
    return st.selectbox(label, values, index=index, format_func=lambda value: labels[value], key=key)


def record_select(
    label: str,
    records: list[dict],
    *,
    blank: str,
    label_for,
    key: str,
) -> int | None:
    """Render a select box of database rows and return the chosen id."""
    labels = {record["id"]: label_for(record) for record in records}
    selected = st.selectbox(
        label,
        [None, *[record["id"] for record in records]],
        format_func=lambda value: blank if value is None else labels[value],
        key=key,
    )
    return selected


def keep_visible_selection(key: str, records: list[dict]) -> None:
    """Drop a stored selection that is no longer in the current list."""
    selected = st.session_state.get(key)
    if selected is not None and selected not in {record["id"] for record in records}:
        st.session_state[key] = None
