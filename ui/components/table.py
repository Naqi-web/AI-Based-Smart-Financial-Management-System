"""Status badges and simple data tables."""

import html

import streamlit as st

from ui.components.layout import empty_state

_TONES = {
    "Paid": "positive",
    "Current": "positive",
    "Income": "positive",
    "Cleared": "positive",
    "Clear": "positive",
    "Resolved": "positive",
    "Pay": "positive",
    "In search": "positive",
    "Active": "danger",
    "Defer": "warning",
    "Not in search": "neutral",
    "Pending": "warning",
    "Partial": "warning",
    "Unpaid": "warning",
    "Outstanding": "warning",
    "Overdue": "danger",
    "Expense": "neutral",
    "Archived": "neutral",
    "Coming Soon": "neutral",
    "High": "danger",
    "Medium": "warning",
    "Low": "positive",
    "Likely late": "danger",
    "Likely on time": "positive",
    "True": "danger",
    "False": "neutral",
    "Due soon": "warning",
    "Optimal": "positive",
    "Not optimal": "warning",
}


def badge_html(label: str) -> str:
    """Return a status badge for a known label."""
    tone = _TONES.get(label, "neutral")
    return f"<span class='sf-badge sf-badge-{tone}'>{html.escape(label)}</span>"


def data_table(
    rows: list[dict[str, str]],
    columns: list[dict[str, str]],
    *,
    empty_title: str = "Nothing to show",
    empty_message: str = "Nothing is stored for this view.",
) -> None:
    """Render rows with optional badges and right-aligned amounts."""
    if not rows:
        empty_state(empty_title, empty_message)
        return

    header_cells = []
    for column in columns:
        css = "sf-num" if column.get("kind") == "amount" else ""
        header_cells.append(f"<th class='{css}'>{html.escape(column['label'])}</th>")
    header = "".join(header_cells)
    body = "".join(_row_html(row, columns) for row in rows)
    st.markdown(
        "<div class='sf-table-wrap'><table class='sf-table'>"
        f"<thead><tr>{header}</tr></thead>"
        f"<tbody>{body}</tbody>"
        "</table></div>",
        unsafe_allow_html=True,
    )


def action_table(
    records: list[dict],
    columns: list[dict[str, str]],
    *,
    values,
    render_actions,
    on_open=None,
    open_column: str | None = None,
    key_prefix: str = "row",
    empty_title: str = "Nothing to show",
    empty_message: str = "Nothing is stored for this view.",
    render_select=None,
    select_label: str = "Select",
) -> None:
    """Render one grid. Clicking the named entry opens its details.

    ``render_select(record)``, when given, draws a narrow first column, such as a checkbox.
    """
    if not records:
        empty_state(empty_title, empty_message)
        return

    click_column = open_column or (columns[0]["key"] if on_open is not None else None)
    lead = 1 if render_select is not None else 0
    tracks = ("4.25rem " if lead else "") + " ".join(_column_track(column) for column in columns) + " 13.5rem"
    st.markdown(
        f"<div class='sf-grid-meta'>Entries: {len(records)}</div>"
        f"<style>.st-key-sfgrid_{key_prefix}{{--sf-tracks:{tracks};}}</style>",
        unsafe_allow_html=True,
    )
    with st.container(key=f"sfgrid_{key_prefix}"):
        with st.container(key=f"sfhead_{key_prefix}"):
            header = st.columns(len(columns) + 1 + lead, gap="small", vertical_alignment="center")
            if lead:
                header[0].markdown(f"<div class='sf-col-head'>{html.escape(select_label)}</div>", unsafe_allow_html=True)
                header = header[1:]
            for index, column in enumerate(columns):
                css = "sf-col-head sf-col-end" if column.get("kind") == "amount" else "sf-col-head"
                header[index].markdown(
                    f"<div class='{css}'>{html.escape(column['label'])}</div>",
                    unsafe_allow_html=True,
                )
            header[-1].markdown("<div class='sf-col-head'>Actions</div>", unsafe_allow_html=True)
        for record in records:
            display = values(record)
            row_id = record["id"]
            with st.container(key=f"gridrow_{key_prefix}_{row_id}"):
                cells = st.columns(len(columns) + 1 + lead, gap="small", vertical_alignment="center")
                if lead:
                    with cells[0]:
                        render_select(record)
                    cells = cells[1:]
                for index, column in enumerate(columns):
                    value = str(display.get(column["key"], ""))
                    with cells[index]:
                        if on_open is not None and column["key"] == click_column:
                            if st.button(
                                value or "—",
                                key=f"open_{key_prefix}_{row_id}",
                                type="tertiary",
                                width="stretch",
                            ):
                                on_open(record)
                            continue
                        kind = column.get("kind", "text")
                        if kind == "badge":
                            content = badge_html(value)
                            css = "sf-col-text"
                        elif kind == "amount":
                            content = html.escape(value)
                            css = "sf-col-amount"
                        else:
                            content = html.escape(value)
                            css = "sf-col-text"
                        st.markdown(f"<div class='{css}'>{content}</div>", unsafe_allow_html=True)
                with cells[-1]:
                    render_actions(record)


def _column_track(column: dict[str, str]) -> str:
    """Return a grid track wide enough for the column, including a longer badge."""
    if column.get("weight"):
        weight = float(column["weight"])
    else:
        kind = column.get("kind", "text")
        if kind == "amount":
            weight = 1.15
        elif kind == "badge":
            weight = 0.8
        elif column.get("wrap"):
            weight = 1.7
        else:
            weight = 1.05
    minimum = column.get("min") or "0"
    return f"minmax({minimum},{weight}fr)"


def blocked_action(message: str) -> None:
    """Show an info icon. Hovering it explains why the action is unavailable."""
    safe = html.escape(message)
    st.markdown(
        "<div class='sf-info-tip' tabindex='0' title='"
        f"{safe}'>"
        "<span class='sf-info-icon' aria-hidden='true'>i</span>"
        f"<span class='sf-info-bubble' role='tooltip'>{safe}</span>"
        "</div>",
        unsafe_allow_html=True,
    )


def _row_html(row: dict[str, str], columns: list[dict[str, str]]) -> str:
    cells = []
    for column in columns:
        value = row.get(column["key"], "")
        kind = column.get("kind", "text")
        if kind == "badge":
            content = badge_html(value)
            css = ""
        elif kind == "amount":
            content = html.escape(value)
            css = "sf-num"
        else:
            content = html.escape(value)
            css = "sf-wrap" if column.get("wrap") else ""
        cells.append(f"<td class='{css}'>{content}</td>")
    return f"<tr>{''.join(cells)}</tr>"
