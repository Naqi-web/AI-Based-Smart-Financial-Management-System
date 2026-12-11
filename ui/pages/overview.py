"""Overview dashboard backed by the local ledger."""

import html
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from database.money import from_minor_units
from database.services.catalog import dashboard
from ui.components import page_header
from ui.feedback import save, show_flash
from ui.formatting import category_label, money, month_label


def render() -> None:
    """Render live cash, income, expenses, and unpaid balances."""
    show_flash()
    page_header(
        "Overview",
        "Cash on hand, what customers still owe, and bills that are still open.",
        icon="space_dashboard",
    )
    snapshot, error = save(dashboard)
    if error:
        st.error(error)
        return

    summary = snapshot["summary"]
    with st.container(key="dash"):
        st.markdown(_top(snapshot), unsafe_allow_html=True)
        with st.container(key="dash_chart"):
            st.markdown(
                _card_head(
                    "Income and expenses",
                    "Each month, from recorded transactions.",
                    "bar_chart",
                ),
                unsafe_allow_html=True,
            )
            if summary["monthly"]:
                _income_expense_chart(summary["monthly"])
            else:
                st.markdown(
                    "<p class='sf-dash-quiet'>No cash movement yet.</p>",
                    unsafe_allow_html=True,
                )
        st.markdown(_categories(snapshot), unsafe_allow_html=True)
        st.markdown(_activity(snapshot), unsafe_allow_html=True)


def _top(snapshot: dict) -> str:
    summary = snapshot["summary"]
    opening_note = "From your profile" if snapshot["has_profile"] else "No profile saved"
    empty = ""
    if snapshot["is_empty"]:
        empty = (
            "<p class='sf-dash-empty-note'>"
            "No records yet. Unpaid invoices and unpaid bills will not change available cash."
            "</p>"
        )
    return (
        "<div class='sf-dash'>"
        "<section class='sf-dash-hero'>"
        "<div class='sf-dash-cash'>"
        "<div class='sf-dash-kicker'>"
        "<span class='sf-dash-icon material-symbols-rounded'>account_balance_wallet</span>"
        "Available cash"
        "</div>"
        f"<div class='sf-dash-cash-value'>{html.escape(money(summary['available_balance']))}</div>"
        "<p class='sf-dash-formula'>Opening balance + income − expenses</p>"
        f"{empty}"
        "</div>"
        "<div class='sf-dash-parts'>"
        + _part("Opening", opening_note, money(summary["opening_balance"]))
        + _part("Income", "Including customer receipts", money(summary["total_income"]), "plus")
        + _part("Expenses", "Including bill payments", money(summary["total_expenses"]), "minus")
        + _part("Net cash flow", "Income − expenses", money(summary["net_cash_flow"]), _flow_tone(summary["net_cash_flow"]))
        + "</div></section>"
        "<section class='sf-dash-split'>"
        + _metric(
            "Customer outstanding",
            money(summary["total_customer_outstanding"]),
            "Unpaid invoices. Not part of available cash.",
            "group",
        )
        + _metric(
            "Bills outstanding",
            money(summary["total_bills_outstanding"]),
            "Unpaid bills. Cash changes only when a bill is paid.",
            "request_quote",
        )
        + "</section></div>"
    )


def _activity(snapshot: dict) -> str:
    return (
        "<div class='sf-dash'>"
        "<section class='sf-dash-panels'>"
        + _panel(
            "Recent transactions",
            "Latest money in and money out.",
            "receipt_long",
            _transactions(snapshot["recent_transactions"]),
        )
        + _panel(
            "Upcoming bills",
            "A balance that is not past the due date.",
            "event",
            _bill_list(snapshot["upcoming_bills"], "No upcoming bills."),
        )
        + _panel(
            "Overdue bills",
            "A remaining balance past the due date.",
            "warning",
            _bill_list(snapshot["overdue_bills"], "No overdue bills."),
        )
        + "</section></div>"
    )


def _flow_tone(amount: int) -> str | None:
    if amount > 0:
        return "plus"
    if amount < 0:
        return "minus"
    return None


def _categories(snapshot: dict) -> str:
    rows = sorted(
        snapshot["expense_by_category"],
        key=lambda row: (-row["amount"], row["category"]),
    )
    if not rows:
        body = "<p class='sf-dash-quiet'>No expenses yet.</p>"
    else:
        body = "<div class='sf-dash-rows'>" + "".join(
            _entry(category_label(row["category"]), "", money(row["amount"]))
            for row in rows
        ) + "</div>"
    return (
        "<div class='sf-dash'><article class='sf-dash-card'>"
        + _card_head("Expense categories", "Expenses grouped by category, including bill payments.", "pie_chart")
        + body
        + "</article></div>"
    )


def _part(label: str, note: str, value: str, tone: str | None = None) -> str:
    css = f" sf-dash-amount-{tone}" if tone else ""
    return (
        "<div class='sf-dash-part'>"
        "<div class='sf-dash-part-copy'>"
        f"<span class='sf-dash-part-label'>{html.escape(label)}</span>"
        f"<span class='sf-dash-part-note'>{html.escape(note)}</span>"
        "</div>"
        f"<strong class='sf-dash-part-value{css}'>{html.escape(value)}</strong>"
        "</div>"
    )


def _metric(label: str, value: str, hint: str, icon: str) -> str:
    return (
        "<article class='sf-dash-metric'>"
        "<div class='sf-dash-metric-top'>"
        f"<div class='sf-dash-metric-label'>{html.escape(label)}</div>"
        f"<span class='sf-dash-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        "</div>"
        f"<div class='sf-dash-metric-value'>{html.escape(value)}</div>"
        f"<p class='sf-dash-metric-hint'>{html.escape(hint)}</p>"
        "</article>"
    )


def _panel(title: str, description: str, icon: str, body: str) -> str:
    return (
        "<article class='sf-dash-card'>"
        f"{_card_head(title, description, icon)}"
        f"{body}"
        "</article>"
    )


def _card_head(title: str, description: str, icon: str) -> str:
    return (
        "<div class='sf-dash-card-head'>"
        f"<span class='sf-dash-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        "<div>"
        f"<h2>{html.escape(title)}</h2>"
        f"<p>{html.escape(description)}</p>"
        "</div></div>"
    )


def _transactions(rows: list[dict]) -> str:
    if not rows:
        return "<p class='sf-dash-quiet'>No transactions yet.</p>"
    body = "".join(
        _entry(
            row["description"] or category_label(row["category"]),
            f"{_short_date(row['transaction_date'])} · {row['transaction_type'].capitalize()}",
            money(row["amount"]),
        )
        for row in rows[:6]
    )
    return f"<div class='sf-dash-rows'>{body}</div>"


def _bill_list(rows: list[dict], empty: str) -> str:
    if not rows:
        return f"<p class='sf-dash-quiet'>{html.escape(empty)}</p>"
    body = "".join(
        _entry(
            bill["bill_number"],
            f"Due {_short_date(bill['due_date'])} · {bill['status']}",
            money(bill["outstanding"]),
        )
        for bill in rows[:6]
    )
    return f"<div class='sf-dash-rows'>{body}</div>"


def _entry(title: str, meta: str, amount: str) -> str:
    detail = f"<div class='sf-dash-row-meta'>{html.escape(meta)}</div>" if meta else ""
    return (
        "<div class='sf-dash-row'>"
        "<div class='sf-dash-row-main'>"
        f"<div class='sf-dash-row-title'>{html.escape(title)}</div>"
        f"{detail}"
        "</div>"
        f"<div class='sf-dash-row-amount'>{html.escape(amount)}</div>"
        "</div>"
    )


def _short_date(value: str) -> str:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        return str(value)
    return f"{parsed.day} {parsed.strftime('%b %Y')}"


def _income_expense_chart(monthly: list[dict]) -> None:
    frame = pd.DataFrame(
        [
            {
                "month": month_label(row["month"]),
                "Income": float(from_minor_units(row["income"])),
                "Expenses": float(from_minor_units(row["expenses"])),
            }
            for row in monthly
        ]
    )
    melted = frame.melt("month", var_name="Series", value_name="Amount")
    order = frame["month"].tolist()
    chart = (
        alt.Chart(melted)
        .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=14)
        .encode(
            x=alt.X("month:N", title=None, sort=order, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Amount:Q", title=None, axis=alt.Axis(format=",.0f", grid=True)),
            color=alt.Color(
                "Series:N",
                scale=alt.Scale(domain=["Income", "Expenses"], range=["#C8743F", "#3F86A8"]),
                legend=alt.Legend(orient="top", title=None),
            ),
            xOffset="Series:N",
            tooltip=["month", "Series", alt.Tooltip("Amount:Q", format=",.2f", title="PKR")],
        )
        .properties(height=220)
        .configure(background="transparent")
        .configure_view(stroke=None, fill="transparent")
        .configure_axis(
            gridColor="#DCE1E8",
            domainColor="#DCE1E8",
            labelColor="#5B6675",
            titleColor="#5B6675",
            tickColor="#DCE1E8",
            labelFont="Segoe UI",
            labelFontSize=12,
            labelPadding=8,
        )
        .configure_legend(
            labelFont="Segoe UI",
            labelColor="#1B2430",
            labelFontSize=12,
            symbolStrokeWidth=0,
            padding=0,
            offset=0,
        )
    )
    st.altair_chart(chart, width="stretch", theme=None)
