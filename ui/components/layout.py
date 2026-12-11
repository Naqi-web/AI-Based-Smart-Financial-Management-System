"""Page chrome: headers, notes, and empty states."""

import html

import streamlit as st


def page_header(
    title: str,
    description: str,
    *,
    icon: str | None = None,
    action_label: str | None = None,
    action_icon: str | None = None,
    action_key: str | None = None,
    action_weight: float = 1.3,
) -> bool:
    """Render a page title and optional action. Returns True when the action is clicked."""
    if action_label is None:
        _title_block(title, description, icon)
        return False

    title_col, action_col = st.columns([5, action_weight], vertical_alignment="center")
    with title_col:
        _title_block(title, description, icon)
    with action_col:
        return st.button(
            action_label,
            key=action_key,
            icon=action_icon,
            type="primary",
            width="content",
        )


def section_header(title: str, description: str | None = None, icon: str | None = None) -> None:
    """Render a heading for a content section."""
    detail = f"<p>{html.escape(description)}</p>" if description else ""
    mark = (
        f"<span class='sf-section-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        if icon
        else ""
    )
    st.markdown(
        "<div class='sf-section-header'>"
        "<div class='sf-section-title'>"
        f"{mark}<h2>{html.escape(title)}</h2>"
        "</div>"
        f"{detail}"
        "</div>",
        unsafe_allow_html=True,
    )


def demo_note(message: str = "Nothing is stored for this section yet.") -> None:
    """Show a short note under a section that has no stored records."""
    st.markdown(
        f"<div class='sf-demo-note'>{html.escape(message)}</div>",
        unsafe_allow_html=True,
    )


def placeholder_notice(message: str) -> None:
    """Explain that an action is not available yet."""
    st.markdown(
        f"<div class='sf-notice'>{html.escape(message)}</div>",
        unsafe_allow_html=True,
    )


def empty_state(title: str, message: str) -> None:
    """Render one intentional empty section."""
    st.markdown(
        "<div class='sf-empty'>"
        f"<h3>{html.escape(title)}</h3>"
        f"<p>{html.escape(message)}</p>"
        "</div>",
        unsafe_allow_html=True,
    )


def empty_grid(items: list[tuple[str, str]]) -> None:
    """Render several empty sections in a responsive grid."""
    cards = "".join(
        "<div class='sf-empty'>"
        f"<h3>{html.escape(title)}</h3>"
        f"<p>{html.escape(message)}</p>"
        "</div>"
        for title, message in items
    )
    st.markdown(f"<div class='sf-empty-grid'>{cards}</div>", unsafe_allow_html=True)


def _title_block(title: str, description: str, icon: str | None = None) -> None:
    mark = (
        f"<span class='sf-page-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        if icon
        else ""
    )
    st.markdown(
        "<div class='sf-page-header'>"
        "<div class='sf-page-kicker'>"
        f"{mark}<h1>{html.escape(title)}</h1>"
        "</div>"
        f"<p>{html.escape(description)}</p>"
        "</div>",
        unsafe_allow_html=True,
    )
