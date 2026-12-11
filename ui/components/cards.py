"""Summary cards and supporting lists."""

import html

import streamlit as st


def stat_cards(items: list[dict[str, str]]) -> None:
    """Render a row of statistic cards."""
    cards = "".join(_stat_card(item) for item in items)
    st.markdown(f"<div class='sf-stat-grid'>{cards}</div>", unsafe_allow_html=True)


def _stat_card(item: dict[str, str]) -> str:
    icon = item.get("icon")
    icon_html = (
        f"<span class='sf-stat-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        if icon
        else ""
    )
    return (
        "<article class='sf-stat'>"
        "<div class='sf-stat-top'>"
        f"<div class='sf-stat-label'>{html.escape(item['label'])}</div>"
        f"{icon_html}</div>"
        f"<div class='sf-stat-value'>{html.escape(item['value'])}</div>"
        f"<div class='sf-stat-hint'>{html.escape(item['hint'])}</div>"
        "</article>"
    )


def detail_list(items: list[dict[str, str]]) -> None:
    """Render label and value rows."""
    rows = "".join(
        "<div class='sf-detail'>"
        "<div>"
        f"<div class='sf-detail-label'>{html.escape(item['label'])}</div>"
        f"<span class='sf-detail-note'>{html.escape(item['note'])}</span>"
        "</div>"
        f"<div class='sf-detail-value'>{html.escape(item['value'])}</div>"
        "</div>"
        for item in items
    )
    st.markdown(rows, unsafe_allow_html=True)


def insight_cards(items: list[dict[str, str]]) -> None:
    """Render planned-feature cards with a shared status."""
    cards = "".join(
        "<article class='sf-insight'>"
        f"<h3>{html.escape(item['title'])}</h3>"
        f"<p>{html.escape(item['summary'])}</p>"
        "<span class='sf-badge sf-badge-neutral'>Coming Soon</span>"
        "</article>"
        for item in items
    )
    st.markdown(f"<div class='sf-insight-grid'>{cards}</div>", unsafe_allow_html=True)
