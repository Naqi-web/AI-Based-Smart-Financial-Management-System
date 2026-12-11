"""Bill Payment Optimizer on AI Insights. The search only recommends a plan."""

import html
from datetime import date

import streamlit as st

from database.errors import DatabaseError
from ai.optimization.bill_optimizer import MAX_CANDIDATES, OPTIMALITY, list_outstanding_bills, optimize
from ai.optimization.ucs import PAY
from database.services.financial_service import calculate_cash_flow_summary
from ui.components import action_table, data_table, empty_state, section_header, stat_cards
from ui.feedback import save
from ui.formatting import bill_category_label, major_text, money, parse_amount


def render_bill_optimizer() -> None:
    """Let the owner choose a budget and a candidate set, then show the UCS plan."""
    section_header(
        "Bill Payment Optimization",
        "Uniform Cost Search recommends which selected bills to pay. It does not record a payment.",
        icon="account_balance_wallet",
    )
    as_of = date.today()
    cash, cash_error = save(lambda: calculate_cash_flow_summary()["available_balance"])
    bills, bills_error = save(lambda: list_outstanding_bills(as_of=as_of))
    if cash_error or bills_error:
        st.error(cash_error or bills_error)
        return
    available = int(cash or 0)
    outstanding = bills or []
    st.markdown(_cash_card(available), unsafe_allow_html=True)
    if not outstanding:
        empty_state(
            "No outstanding bills",
            "Paid bills are excluded. Add a bill from Bills & Payments when there is something to schedule.",
        )
        return

    _prepare_widgets(available, outstanding)
    budget_text = st.text_input(
        "Optimization budget (PKR)",
        key="ucs_budget",
        help="This can be lower than available cash. It cannot be higher.",
    )
    st.caption(
        f"Available cash is {money(available)}. Unpaid customer invoices are not part of this budget."
    )
    selected = _selected_ids(outstanding)
    _inclusion_note(outstanding, selected)
    st.caption(
        f"Tick the bills to include (up to {MAX_CANDIDATES}), then click Optimize. "
        "Bills are listed by due date. Click a bill number to open it."
    )
    select_col, clear_col, _spacer = st.columns([1.2, 1.2, 5], vertical_alignment="center")
    with select_col:
        st.button("Select all", key="ucs_select_all", icon=":material/done_all:", width="stretch",
                  on_click=_set_all, args=(outstanding, True))
    with clear_col:
        st.button("Clear", key="ucs_clear_all", icon=":material/remove_done:", width="stretch",
                  on_click=_set_all, args=(outstanding, False))
    action_table(
        _ordered_candidates(outstanding),
        [
            {"key": "order", "label": "Order"},
            {"key": "bill", "label": "Bill"},
            {"key": "category", "label": "Category"},
            {"key": "outstanding", "label": "Outstanding", "kind": "amount"},
            {"key": "due", "label": "Due"},
            {"key": "status", "label": "Status", "kind": "badge"},
            {"key": "included", "label": "This search", "kind": "badge", "weight": "1.15", "min": "6.75rem"},
        ],
        values=lambda bill: _candidate_row(bill, selected),
        render_actions=_open_button("bill"),
        on_open=_go_to_bill,
        open_column="bill",
        key_prefix="ucs_bill",
        empty_title="No outstanding bills",
        empty_message="Paid bills are excluded.",
        render_select=_checkbox(selected),
        select_label="Pay?",
    )
    if st.button("Optimize", type="primary", icon=":material/manage_search:", key="run_optimizer",
                 disabled=not selected):
        _run(budget_text, selected, as_of)
    _show_plan(budget_text, selected)


def _pick_key(bill_id: int) -> str:
    return f"ucs_pick_{bill_id}"


def _prepare_widgets(available: int, outstanding: list[dict]) -> None:
    if "ucs_budget" not in st.session_state:
        st.session_state["ucs_budget"] = major_text(available)
    preselect = len(outstanding) <= MAX_CANDIDATES
    for bill in outstanding:
        key = _pick_key(int(bill["id"]))
        if key not in st.session_state:
            st.session_state[key] = preselect


def _selected_ids(outstanding: list[dict]) -> list[int]:
    return [int(bill["id"]) for bill in outstanding if st.session_state.get(_pick_key(int(bill["id"])))]


def _set_all(outstanding: list[dict], value: bool) -> None:
    ordered = sorted(outstanding, key=lambda bill: (bill["due_date"], bill["bill_number"], int(bill["id"])))
    for index, bill in enumerate(ordered):
        st.session_state[_pick_key(int(bill["id"]))] = value and index < MAX_CANDIDATES


def _checkbox(selected: list[int]):
    full = len(selected) >= MAX_CANDIDATES

    def render(record: dict) -> None:
        bill_id = int(record["id"])
        st.checkbox(
            f"Include {record['bill_number']}",
            key=_pick_key(bill_id),
            label_visibility="collapsed",
            disabled=full and bill_id not in selected,
        )
    return render


def _run(budget_text: str, selected: list[int], as_of: date) -> None:
    try:
        budget = parse_amount(budget_text)
        result = optimize(budget=budget, bill_ids=list(selected), as_of=as_of)
    except DatabaseError as exc:
        st.session_state.pop("ucs_plan", None)
        st.error(str(exc))
        return
    except Exception:
        st.session_state.pop("ucs_plan", None)
        st.error("The optimizer could not finish. No bill was paid and nothing was changed.")
        return
    st.session_state["ucs_plan"] = {
        "signature": _signature(budget_text, selected),
        "result": result,
    }


def _show_plan(budget_text: str, selected: list[int]) -> None:
    stored = st.session_state.get("ucs_plan")
    if not stored:
        return
    if stored["signature"] != _signature(budget_text, selected):
        st.caption("The budget or the selected bills changed. Click Optimize again to refresh the plan.")
        return
    result = stored["result"]
    plan = result.plan
    stat_cards(
        [
            {
                "label": "Selected budget",
                "value": money(plan.budget),
                "hint": f"Available cash {money(result.available_cash)}",
                "icon": "account_balance_wallet",
            },
            {
                "label": "Amount to pay",
                "value": money(plan.spent),
                "hint": f"Remaining budget {money(plan.remaining)}",
                "icon": "payments",
            },
            {
                "label": "Bills to pay",
                "value": str(len(plan.pay)),
                "hint": f"{len(plan.defer)} deferred",
                "icon": "checklist",
            },
            {
                "label": "Deferral score",
                "value": f"{plan.total_penalty:,}",
                "hint": "Estimated urgency, not a fine",
                "icon": "speed",
            },
        ]
    )
    st.caption("Pay the bills in this order, most urgent first. Deferred bills follow. Click a bill to open it.")
    action_table(
        _plan_rows(plan.decisions),
        [
            {"key": "order", "label": "Order"},
            {"key": "bill", "label": "Bill"},
            {"key": "action", "label": "Action", "kind": "badge"},
            {"key": "outstanding", "label": "Outstanding", "kind": "amount"},
            {"key": "score", "label": "Urgency"},
            {"key": "due", "label": "Due"},
        ],
        values=lambda row: row,
        render_actions=_open_button("plan"),
        on_open=_go_to_bill,
        open_column="bill",
        key_prefix="ucs_plan",
        empty_title="No plan",
        empty_message="Click Optimize after ticking a bill.",
    )
    _comparison(result)
    st.markdown(
        "<p class='sf-report-note'>"
        f"{html.escape(result.scope_note)} {html.escape(OPTIMALITY)} "
        f"Explored {plan.stats.explored:,} states, generated {plan.stats.generated:,}, "
        f"and pruned {plan.stats.pruned:,} repeated states. "
        "Record any payment you accept from Bills &amp; Payments. This search does not pay a bill."
        "</p>",
        unsafe_allow_html=True,
    )


def _comparison(result) -> None:
    """Show UCS beside exhaustive enumeration and priority sorting (CLO 2 validation)."""
    comparison = result.comparison
    if comparison is None:
        return
    numbers = {d.candidate.bill_id: d.candidate.bill_number for d in result.plan.decisions}
    best = comparison.exhaustive.total_penalty
    rows = []
    for method in (comparison.ucs, comparison.exhaustive, comparison.priority):
        rows.append(
            {
                "method": method.method,
                "paid": ", ".join(numbers.get(i, str(i)) for i in method.paid_ids) or "none",
                "spent": money(method.spent),
                "score": f"{method.total_penalty:,}",
                "result": "Optimal" if method.total_penalty == best else "Not optimal",
                "work": (
                    f"{method.combinations_checked:,} states expanded" if method.method == "Uniform Cost Search"
                    else f"{method.combinations_checked:,} combinations" if method.method == "Exhaustive enumeration"
                    else "one pass, most urgent first"
                ),
            }
        )
    section_header(
        "Validation",
        "The same bills and budget solved three ways. Exhaustive enumeration gives the true minimum.",
        icon="fact_check",
    )
    data_table(
        rows,
        [
            {"key": "method", "label": "Method"},
            {"key": "paid", "label": "Bills paid", "wrap": "true"},
            {"key": "spent", "label": "Spent", "kind": "amount"},
            {"key": "score", "label": "Deferral score"},
            {"key": "result", "label": "Result", "kind": "badge"},
            {"key": "work", "label": "Work done", "wrap": "true"},
        ],
    )
    if comparison.priority_gap > 0:
        st.caption(
            f"Priority sorting is {comparison.priority_gap:,} points worse than the optimum here, "
            "because paying the most urgent bill first can block a better combination."
        )


def _go_to_bill(record: dict) -> None:
    st.session_state.active_page = "bills"
    st.session_state.open_bill_id = int(record["id"])
    st.rerun()


def _open_button(prefix: str):
    def render(record: dict) -> None:
        if st.button(
            "Open",
            key=f"ucs_open_{prefix}_{record['id']}",
            icon=":material/open_in_new:",
            width="content",
        ):
            _go_to_bill(record)
    return render


def _ordered_candidates(outstanding: list[dict]) -> list[dict]:
    ordered = sorted(outstanding, key=lambda bill: (bill["due_date"], bill["bill_number"], int(bill["id"])))
    rows = []
    for index, bill in enumerate(ordered, start=1):
        row = dict(bill)
        row["order"] = str(index)
        rows.append(row)
    return rows


def _plan_rows(decisions) -> list[dict]:
    ordered = sorted(
        decisions,
        key=lambda item: (item.action != PAY, -item.candidate.penalty.score, item.candidate.bill_number),
    )
    rows = []
    for index, decision in enumerate(ordered, start=1):
        bill = decision.candidate
        rows.append(
            {
                "id": bill.bill_id,
                "order": str(index),
                "bill": bill.bill_number,
                "action": "Pay" if decision.action == PAY else "Defer",
                "outstanding": money(bill.outstanding),
                "score": f"{bill.penalty.score:,}",
                "due": _short_date(bill.due_date),
            }
        )
    return rows


def _candidate_row(bill: dict, selected: list[int]) -> dict[str, str]:
    included = int(bill["id"]) in selected
    return {
        "order": bill["order"],
        "bill": bill["bill_number"],
        "category": bill_category_label(bill["category"]),
        "outstanding": money(int(bill["outstanding"])),
        "due": _short_date(bill["due_date"]),
        "status": bill["status"],
        "included": "In search" if included else "Not in search",
    }


def _inclusion_note(outstanding: list[dict], selected: list[int]) -> None:
    total = len(outstanding)
    chosen = len(selected)
    if total > MAX_CANDIDATES:
        message = (
            f"{total} bills are outstanding. Tick up to {MAX_CANDIDATES}. "
            f"{chosen} are in this search, and the other {total - chosen} are left out on purpose."
        )
    elif chosen == total:
        message = f"All {total} outstanding bills are in this search."
    else:
        message = (
            f"{chosen} of {total} outstanding bills are in this search. "
            "The plan will not cover the bills you leave out."
        )
    st.caption(message)


def _cash_card(available: int) -> str:
    return (
        "<section class='sf-monitor-status'>"
        "<div class='sf-monitor-status-lead'>"
        "<div class='sf-dash-kicker'>"
        "<span class='sf-dash-icon material-symbols-rounded'>account_balance_wallet</span>"
        "Available cash</div>"
        f"<div class='sf-dash-cash-value'>{html.escape(money(available))}</div>"
        "</div>"
        "<div class='sf-monitor-status-copy'>"
        "<p class='sf-dash-formula'>Opening balance plus income, minus expenses. "
        "Unpaid invoices and unpaid bills do not change this figure.</p>"
        "<p class='sf-dash-formula'>The optimization budget starts at this amount and can be set lower.</p>"
        "</div></section>"
    )


def _signature(budget_text: str, selected: list[int]) -> tuple:
    return (budget_text.strip(), tuple(selected))


def _short_date(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return value
    return f"{parsed.day} {parsed.strftime('%b %Y')}"
