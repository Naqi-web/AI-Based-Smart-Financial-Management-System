"""Financial Risk Detection tab (CLO 3)."""

import html

import streamlit as st

from ai.risk_detection import assess_risk
from ai.risk_detection.rules import CASH_PROPOSITIONS, CASH_RULES, INVOICE_PROPOSITIONS, INVOICE_RULES
from ui.components import data_table, section_header, stat_cards
from ui.feedback import save
from ui.formatting import money


def render_risk_panel() -> None:
    section_header(
        "Financial Risk Detection",
        "Propositional rules classify each customer, each open invoice, and the cash position as Low, Medium, or High risk.",
        icon="crisis_alert",
    )
    report, error = save(assess_risk)
    if error:
        st.error(error)
        return
    cash = report.cash
    stat_cards(
        [
            {"label": "Cash position", "value": cash.level, "hint": f"{len(cash.fired)} cash rules fired", "icon": "account_balance"},
            {"label": "High-risk customers", "value": str(report.counts["High"]), "hint": "Review these first", "icon": "warning"},
            {"label": "Medium-risk customers", "value": str(report.counts["Medium"]), "hint": "Keep an eye on these", "icon": "error"},
            {"label": "Low-risk customers", "value": str(report.counts["Low"]), "hint": "No high or medium rule fired", "icon": "verified"},
        ]
    )
    figures = cash.figures
    reasons = " ".join(f"{r.rule_id} ({r.expression}): {r.explanation}" for r in cash.fired) or "No cash rule fired."
    st.markdown(
        "<p class='sf-report-note'>"
        f"Available cash {html.escape(money(figures['available']))}. Open bills {html.escape(money(figures['bills_outstanding']))}, "
        f"of which {html.escape(money(figures['near_bills_outstanding']))} are overdue or due within 7 days. "
        f"Customers owe {html.escape(money(figures['receivables']))}, of which {html.escape(money(figures['overdue_receivables']))} is overdue. "
        f"<br>{html.escape(reasons)}</p>",
        unsafe_allow_html=True,
    )

    section_header("Customers", "Each customer takes the highest level among their open invoices.", icon="group")
    data_table(
        [
            {
                "customer": c.customer_name,
                "level": c.level,
                "outstanding": money(c.outstanding),
                "open": str(c.open_invoices),
                "late": str(c.earlier_late),
                "days": str(c.max_days_overdue),
                "why": " ".join(c.reasons),
            }
            for c in report.customers
        ],
        [
            {"key": "customer", "label": "Customer"},
            {"key": "level", "label": "Risk", "kind": "badge"},
            {"key": "outstanding", "label": "Outstanding", "kind": "amount"},
            {"key": "open", "label": "Open invoices"},
            {"key": "late", "label": "Late before"},
            {"key": "days", "label": "Most days overdue"},
            {"key": "why", "label": "Rules fired", "wrap": "true"},
        ],
        empty_title="No customers yet",
        empty_message="Add customers and invoices to see their risk level.",
    )

    section_header("Open invoices", "Truth values of each proposition and the rules that fired.", icon="receipt_long")
    data_table(
        [
            {
                "invoice": r.invoice_number,
                "customer": r.customer_name,
                "level": r.level,
                "outstanding": money(r.outstanding),
                "due": r.due_date,
                "facts": "  ".join(f"{k}={'T' if v else 'F'}" for k, v in r.facts.items()),
                "rules": ", ".join(f"{x.rule_id} ({x.expression})" for x in r.fired) or "none",
            }
            for r in report.invoices
        ],
        [
            {"key": "invoice", "label": "Invoice"},
            {"key": "customer", "label": "Customer"},
            {"key": "level", "label": "Risk", "kind": "badge"},
            {"key": "outstanding", "label": "Outstanding", "kind": "amount"},
            {"key": "due", "label": "Due"},
            {"key": "facts", "label": "Propositions", "wrap": "true"},
            {"key": "rules", "label": "Rules fired", "wrap": "true"},
        ],
        empty_title="No open invoices",
        empty_message="Every invoice is paid.",
    )

    with st.expander("Knowledge base: propositions and rules"):
        st.markdown("**Invoice propositions**")
        for p in INVOICE_PROPOSITIONS:
            st.markdown(f"- **{p.symbol}**: {p.meaning}")
        st.markdown("**Invoice rules** (a level is Low when no rule fires)")
        for r in INVOICE_RULES:
            st.markdown(f"- {r.rule_id}: IF {r.expression} THEN **{r.level}**. {r.explanation}")
        st.markdown("**Cash propositions**")
        for p in CASH_PROPOSITIONS:
            st.markdown(f"- **{p.symbol}**: {p.meaning}")
        st.markdown("**Cash rules**")
        for r in CASH_RULES:
            st.markdown(f"- {r.rule_id}: IF {r.expression} THEN **{r.level}**. {r.explanation}")
    st.caption(
        "A High label is a prompt to review the account, not proof that a customer is unreliable. "
        "Final decisions stay with the business owner."
    )
