"""Reports calculated from stored transactions, invoices, and bills."""

import html
from datetime import date, datetime

import streamlit as st

from database.services.analytics import PERIODS, build_view, report_csv
from ui.components import page_header, pill_tabs
from ui.feedback import save
from ui.formatting import category_label, money, month_label
from ui.widgets import choice_select

_REPORTS = (
    ("income", "Income", ":material/trending_up:"),
    ("expenses", "Expenses", ":material/trending_down:"),
    ("cash", "Cash flow", ":material/swap_vert:"),
    ("customers", "Customers", ":material/group:"),
    ("bills", "Bills", ":material/request_quote:"),
    ("monthly", "Monthly", ":material/calendar_month:"),
)


def render() -> None:
    """Render filtered financial reports and their CSV downloads."""
    page_header(
        "Reports",
        "Income and expenses follow the selected period. Cash and outstanding balances are current.",
        icon="description",
    )
    if st.session_state.get("reports_tab") not in {item[0] for item in _REPORTS}:
        st.session_state["reports_tab"] = "income"

    period, start, end = _period_controls()
    st.markdown(
        "<p class='sf-report-note'>Income and expenses use this period, and both dates are included. "
        "Available cash, customer outstanding, and bills outstanding stay the current balances.</p>",
        unsafe_allow_html=True,
    )
    selected = pill_tabs(list(_REPORTS), key="reports_tab")
    view, error = save(
        lambda: build_view(
            period=period,
            start=None if start is None else start.isoformat(),
            end=None if end is None else end.isoformat(),
        )
    )
    if error:
        st.error(error)
        return

    with st.container(key="report_board"):
        with st.container(key="report_export"):
            st.download_button(
                "Download CSV",
                data=report_csv(selected, view),
                file_name=f"{selected}-report.csv",
                mime="text/csv",
                icon=":material/download:",
                key=f"export_{selected}",
            )
        st.markdown(_report_body(selected, view), unsafe_allow_html=True)


def _period_controls():
    period_col, start_col, end_col = st.columns([1.15, 1, 1], vertical_alignment="bottom")
    with period_col:
        period = choice_select("Period", PERIODS, key="report_period")
    start = end = None
    if period == "custom":
        with start_col:
            start = st.date_input("From", value=date.today().replace(day=1), key="report_start")
        with end_col:
            end = st.date_input("To", value=date.today(), key="report_end")
    return period, start, end


def _report_body(selected: str, view: dict) -> str:
    if selected == "income":
        return _movement(view, "income", "Income in this period", "trending_up", "total_income", "All income")
    if selected == "expenses":
        return _movement(view, "expenses", "Expenses in this period", "trending_down", "total_expenses", "All expenses")
    if selected == "cash":
        return _cash(view)
    if selected == "customers":
        return _customers(view)
    if selected == "bills":
        return _bills(view)
    return _monthly(view)


def _movement(view: dict, key: str, title: str, icon: str, current_key: str, all_label: str) -> str:
    totals = view["period_totals"]
    parts = ""
    if view["period"]["key"] != "all":
        tone = "plus" if key == "income" else "minus"
        parts = _part(all_label, "Not limited to this period", money(view["current"][current_key]), tone)
    transactions = view["income_transactions"] if key == "income" else view["expense_transactions"]
    categories = view["income_by_category"] if key == "income" else view["expense_by_category"]
    empty = "No income in this period." if key == "income" else "No expenses in this period."
    if transactions:
        body = (
            "<section class='sf-dash-split'>"
            + _card(
                "By category",
                "Each transaction is included once.",
                "pie_chart",
                [_entry(category_label(row["category"]), "", money(row["amount"])) for row in categories],
                "No categories in this period.",
            )
            + _card(
                "Transactions",
                "Stored records in this period.",
                "receipt_long",
                [
                    _entry(
                        row["description"] or category_label(row["category"]),
                        f"{_short_date(row['transaction_date'])} · {category_label(row['category'])}",
                        money(row["amount"]),
                    )
                    for row in transactions
                ],
                empty,
            )
            + "</section>"
        )
    else:
        body = _card("Transactions", view["period"]["label"], "receipt_long", [], empty)
    return _stack(_hero(title, icon, money(totals[key]), view["period"]["label"], parts), body)


def _cash(view: dict) -> str:
    totals = view["period_totals"]
    current = view["current"]
    parts = (
        _part("Income", view["period"]["label"], money(totals["income"]), "plus")
        + _part("Expenses", view["period"]["label"], money(totals["expenses"]), "minus")
        + _part("Net cash flow", "Income − expenses for this period", money(totals["net_cash_flow"]), _tone(totals["net_cash_flow"]))
    )
    months = [
        _entry(
            month_label(row["month"]),
            f"Income {money(row['income'])} · Expenses {money(row['expenses'])}",
            money(row["net"]),
        )
        for row in view["monthly"]
    ]
    body = _card(
        "Months",
        "Income and expenses from transactions in this period.",
        "bar_chart",
        months,
        "No cash movement in this period.",
    )
    return _stack(
        _hero(
            "Available cash",
            "account_balance_wallet",
            money(current["available_balance"]),
            "Current balance. Opening balance plus all income, minus all expenses.",
            parts,
        ),
        body,
    )


def _customers(view: dict) -> str:
    parts = ""
    if view["period"]["key"] != "all":
        parts = _part(
            "Issued in this period",
            "Remaining balance on invoices issued in these dates.",
            money(view["invoice_outstanding"]),
        )
    rows = [
        _entry(
            row["invoice_number"],
            f"{row['customer_name']} · {_short_date(row['issue_date'])} · {row['status']}",
            money(row["outstanding"]),
        )
        for row in view["invoices"]
    ]
    body = _card(
        "Open invoices",
        "Current remaining balance. This does not change available cash.",
        "receipt",
        rows,
        "No outstanding invoices.",
    )
    return _stack(
        _hero(
            "Customer outstanding",
            "group",
            money(view["current"]["customer_outstanding"]),
            "What customers owe now.",
            parts,
        ),
        body,
    )


def _bills(view: dict) -> str:
    scope = "All stored bills." if view["period"]["key"] == "all" else "Bills issued in the selected dates."
    parts = (
        _part("Paid", scope, money(view["paid_bill_total"]), "plus" if view["paid_bill_total"] else None)
        + _part("Unpaid", "Remaining balance, including overdue bills.", money(view["unpaid_bill_outstanding"]))
        + _part(
            "Overdue",
            "Remaining balance past the due date.",
            money(view["overdue_bill_outstanding"]),
            "minus" if view["overdue_bill_outstanding"] else None,
        )
    )
    rows = [
        _entry(
            row["bill_number"],
            f"{row['vendor_name']} · Due {_short_date(row['due_date'])} · {row['status']}",
            money(row["outstanding"]),
        )
        for row in view["bills"]
    ]
    body = _card("Bills", scope, "request_quote", rows, "No bills in this period.")
    return _stack(
        _hero(
            "Bills outstanding",
            "request_quote",
            money(view["current"]["bills_outstanding"]),
            "Current unpaid total. Cash changes only when a bill is paid.",
            parts,
        ),
        body,
    )


def _monthly(view: dict) -> str:
    totals = view["period_totals"]
    parts = (
        _part("Income", "Stored income in this period.", money(totals["income"]), "plus")
        + _part("Expenses", "Stored expenses in this period.", money(totals["expenses"]), "minus")
    )
    months = [
        _entry(
            month_label(row["month"]),
            f"Income {money(row['income'])} · Expenses {money(row['expenses'])}",
            money(row["net"]),
        )
        for row in view["monthly"]
    ]
    body = _card(
        "By month",
        view["period"]["label"],
        "calendar_month",
        months,
        "No cash movement in this period.",
    )
    return _stack(
        _hero(
            "Net cash flow",
            "swap_vert",
            money(totals["net_cash_flow"]),
            "Income minus expenses for this period.",
            parts,
        ),
        body,
    )


def _stack(hero: str, body: str) -> str:
    return f"<div class='sf-dash'>{hero}<div class='sf-report-body'>{body}</div></div>"


def _hero(label: str, icon: str, value: str, formula: str, parts: str = "") -> str:
    solo = "" if parts else " sf-dash-hero-solo"
    side = f"<div class='sf-dash-parts'>{parts}</div>" if parts else ""
    return (
        f"<section class='sf-dash-hero{solo}'>"
        "<div class='sf-dash-cash'>"
        "<div class='sf-dash-kicker'>"
        f"<span class='sf-dash-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        f"{html.escape(label)}</div>"
        f"<div class='sf-dash-cash-value'>{html.escape(value)}</div>"
        f"<p class='sf-dash-formula'>{html.escape(formula)}</p>"
        "</div>"
        f"{side}</section>"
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


def _card(title: str, description: str, icon: str, rows: list[str], empty: str) -> str:
    if rows:
        body = "<div class='sf-dash-rows'>" + "".join(rows) + "</div>"
    else:
        body = f"<p class='sf-dash-quiet'>{html.escape(empty)}</p>"
    return (
        "<article class='sf-dash-card'>"
        "<div class='sf-dash-card-head'>"
        f"<span class='sf-dash-icon material-symbols-rounded'>{html.escape(icon)}</span>"
        "<div>"
        f"<h2>{html.escape(title)}</h2>"
        f"<p>{html.escape(description)}</p>"
        "</div></div>"
        f"{body}</article>"
    )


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


def _tone(amount: int) -> str | None:
    if amount > 0:
        return "plus"
    if amount < 0:
        return "minus"
    return None


def _short_date(value: str) -> str:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        return str(value)
    return f"{parsed.day} {parsed.strftime('%b %Y')}"
