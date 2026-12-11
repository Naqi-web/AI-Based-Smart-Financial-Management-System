"""Bills owed by the business and the payments made toward them."""

from datetime import date, timedelta

import streamlit as st

from database.constants import BILL_OVERDUE, BILL_PAID, BILL_PARTIAL, BILL_PENDING
from database.repositories.bill_repository import create_bill, delete_bill, update_bill
from database.repositories.payment_repository import PAYMENT_DELETE_BLOCKED
from database.services.catalog import bill_detail, list_bill_views
from database.services.financial_service import calculate_total_bills_outstanding, record_bill_payment
from ui.components import action_table, blocked_action, data_table, detail_list, page_header, section_header, stat_cards
from ui.feedback import remember_success, save, show_flash
from ui.formatting import (
    BILL_CATEGORY_OPTIONS,
    PAYMENT_METHODS,
    bill_category_label,
    iso_date,
    major_text,
    method_label,
    money,
    parse_amount,
    partial_overdue_note,
)
from ui.widgets import choice_select

_COLUMNS = [
    {"key": "bill", "label": "Bill"},
    {"key": "vendor", "label": "Vendor"},
    {"key": "due", "label": "Due"},
    {"key": "total", "label": "Total", "kind": "amount"},
    {"key": "paid", "label": "Paid", "kind": "amount"},
    {"key": "remaining", "label": "Remaining", "kind": "amount"},
    {"key": "status", "label": "Status", "kind": "badge"},
]

_PAYMENT_COLUMNS = [
    {"key": "date", "label": "Date"},
    {"key": "amount", "label": "Amount", "kind": "amount"},
    {"key": "method", "label": "Method"},
    {"key": "reference", "label": "Reference"},
]


def render() -> None:
    """Render bills and the payments made against them."""
    if st.session_state.pop("clear_bill_selection", False):
        st.session_state.bill_detail_id = None
    show_flash()
    open_id = st.session_state.pop("open_bill_id", None)
    if open_id:
        _bill_dialog(int(open_id))
    clicked = page_header(
        "Bills & Payments",
        "Bills are amounts the business owes. Paying a bill is what reduces available cash.",
        icon="request_quote",
        action_label="Add Bill",
        action_icon=":material/add:",
        action_key="add_bill",
    )
    if clicked:
        _add_bill_dialog()

    outstanding, error = save(calculate_total_bills_outstanding)
    if error:
        st.error(error)
        return
    stat_cards(
        [
            {
                "label": "Pending bills",
                "value": money(outstanding),
                "hint": "Unpaid bill balances. Not subtracted from available cash until paid.",
                "icon": "request_quote",
            }
        ]
    )

    search_col, status_col, category_col = st.columns(3)
    with search_col:
        query = st.text_input("Search bills", placeholder="Bill number, vendor, or description")
    with status_col:
        status = choice_select(
            "Status",
            (
                (BILL_PENDING, BILL_PENDING),
                (BILL_PARTIAL, BILL_PARTIAL),
                (BILL_PAID, BILL_PAID),
                (BILL_OVERDUE, BILL_OVERDUE),
            ),
            blank="All statuses",
            key="bill_status_filter",
        )
    with category_col:
        category = choice_select(
            "Category",
            BILL_CATEGORY_OPTIONS,
            blank="All categories",
            key="bill_category_filter",
        )
    use_due_dates = st.checkbox("Filter by due date", value=False)
    due_from = due_to = ""
    if use_due_dates:
        start_col, end_col = st.columns(2)
        with start_col:
            due_from = iso_date(st.date_input("Due from", value=date.today().replace(day=1), key="bill_due_from"))
        with end_col:
            due_to = iso_date(st.date_input("Due to", value=date.today(), key="bill_due_to"))
        if due_to < due_from:
            st.error("The end date cannot be earlier than the start date.")
            return
    st.caption("Pending means nothing has been paid and the due date has not passed. A partial payment that is overdue stays Overdue.")

    bills, error = save(
        lambda: list_bill_views(query=query, status=status, category=category, due_from=due_from, due_to=due_to)
    )
    if error:
        st.error(error)
        return
    action_table(
        bills,
        _COLUMNS,
        values=_bill_row,
        render_actions=_bill_actions,
        on_open=_open_bill,
        open_column="bill",
        key_prefix="bill",
        empty_title="No bills yet" if not query.strip() and not status and not category else "No matching bills",
        empty_message="Add a bill when the business owes a supplier. Creating a bill does not reduce cash.",
    )


def _open_bill(bill: dict) -> None:
    _bill_dialog(int(bill["id"]))


@st.dialog("Bill", width="large")
def _bill_dialog(bill_id: int) -> None:
    detail, error = save(lambda: bill_detail(bill_id))
    if error:
        st.error(error)
        return
    _bill_detail(detail)


@st.dialog("New bill", width="large")
def _add_bill_dialog() -> None:
    generation = st.session_state.get("bill_form_generation", 0)
    st.caption("Vendor name and a unique bill number are required.")
    with st.form(f"add_bill_form_{generation}"):
        left, right = st.columns(2)
        with left:
            bill_number = st.text_input("Bill number")
            category = choice_select("Category", BILL_CATEGORY_OPTIONS, key=f"new_bill_category_{generation}")
            description = st.text_input("Description")
            issue = st.date_input("Issue date", value=date.today())
        with right:
            vendor_name = st.text_input("Vendor name")
            amount = st.text_input("Total amount (PKR)", placeholder="1500.00")
            due = st.date_input("Due date", value=date.today() + timedelta(days=14))
        notes = st.text_area("Notes")
        submitted = st.form_submit_button("Save bill", type="primary", icon=":material/save:")
    if not submitted:
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the bill total in PKR, such as 1500.00.")
        return
    _created, error = save(
        lambda: create_bill(
            bill_number=bill_number,
            vendor_name=vendor_name,
            category=category,
            description=description,
            total_amount=minor,
            issue_date=iso_date(issue),
            due_date=iso_date(due),
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state.bill_form_generation = generation + 1
    remember_success("Bill saved. Available cash is unchanged.")
    st.rerun()


def _bill_detail(bill: dict) -> None:
    with st.container(border=True):
        section_header(
            bill["bill_number"],
            f"{bill['vendor_name']} · {money(bill['outstanding'])} remaining",
            icon="request_quote",
        )
        note = partial_overdue_note(bill["status"], bill["total_amount"], bill["outstanding"], kind="bill")
        if note:
            st.warning(note)
        detail_list(
            [
                {"label": "Status", "note": "Calculated from payments and the due date", "value": bill["status"]},
                {"label": "Category", "note": "Expense group", "value": bill_category_label(bill["category"])},
                {"label": "Total", "note": "Amount owed", "value": money(bill["total_amount"])},
                {"label": "Paid", "note": "Payments already made", "value": money(bill["paid"])},
                {"label": "Remaining", "note": "Total minus payments", "value": money(bill["outstanding"])},
                {"label": "Issued", "note": "Issue date", "value": bill["issue_date"]},
                {"label": "Due", "note": "Due date", "value": bill["due_date"]},
            ]
        )
        if bill["description"]:
            st.caption(bill["description"])
        if bill["paid"] == 0:
            if st.button("Delete bill", key=f"delete_bill_{bill['id']}", icon=":material/delete:"):
                _confirm_delete_bill(bill["id"], bill["bill_number"])
        else:
            st.info(
                "This bill has payments, so it cannot be deleted. "
                "The payments and the expense transaction they created stay on record."
            )
        st.caption(PAYMENT_DELETE_BLOCKED)
        if st.checkbox("Edit bill", key=f"edit_bill_{bill['id']}"):
            _edit_bill_form(bill)
        if bill["outstanding"] > 0:
            _payment_form(bill)
        else:
            st.caption("This bill is paid. A further payment would be an overpayment and is not accepted.")
        section_header("Payment history", "Each payment also created one expense transaction.", icon="payments")
        data_table(
            [
                {
                    "date": payment["payment_date"],
                    "amount": money(payment["amount"]),
                    "method": method_label(payment["payment_method"]),
                    "reference": payment["reference"] or "—",
                }
                for payment in bill["payments"]
            ],
            _PAYMENT_COLUMNS,
            empty_title="No payments for this bill",
            empty_message="Record a payment when the business pays some or all of the balance.",
        )


@st.dialog("Delete bill")
def _confirm_delete_bill(bill_id: int, bill_number: str) -> None:
    st.write(
        f"Delete bill {bill_number}? It has no payments. Available cash will not change."
    )
    if st.button("Confirm delete", type="primary", key="confirm_delete_bill"):
        _deleted, error = save(lambda: delete_bill(bill_id))
        if error:
            st.error(error)
            return
        remember_success(f"Bill {bill_number} was deleted. Available cash is unchanged.")
        st.session_state.clear_bill_selection = True
        st.rerun()


def _edit_bill_form(bill: dict) -> None:
    generation = st.session_state.get(f"bill_edit_generation_{bill['id']}", 0)
    with st.form(f"edit_bill_{bill['id']}_{generation}"):
        left, right = st.columns(2)
        with left:
            vendor_name = st.text_input("Vendor name", value=bill["vendor_name"])
            description = st.text_input("Description", value=bill["description"])
            issue = st.date_input("Issue date", value=date.fromisoformat(bill["issue_date"]))
        with right:
            category = choice_select(
                "Category",
                BILL_CATEGORY_OPTIONS,
                selected=bill["category"],
                key=f"edit_bill_category_{bill['id']}_{generation}",
            )
            amount = st.text_input("Total amount (PKR)", value=major_text(bill["total_amount"]))
            due = st.date_input("Due date", value=date.fromisoformat(bill["due_date"]))
        notes = st.text_area("Notes", value=bill["notes"])
        submitted = st.form_submit_button("Update bill", type="primary", icon=":material/save:")
    if not submitted:
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the bill total in PKR, such as 1500.00.")
        return
    _updated, error = save(
        lambda: update_bill(
            bill["id"],
            vendor_name=vendor_name,
            category=category,
            description=description,
            total_amount=minor,
            issue_date=iso_date(issue),
            due_date=iso_date(due),
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state[f"bill_edit_generation_{bill['id']}"] = generation + 1
    remember_success("Bill updated.")
    st.rerun()


def _payment_form(bill: dict) -> None:
    section_header("Record payment", "A bill payment is saved together with one expense transaction.", icon="payments")
    generation = st.session_state.get(f"bill_payment_generation_{bill['id']}", 0)
    with st.form(f"pay_bill_{bill['id']}_{generation}"):
        left, right = st.columns(2)
        with left:
            amount = st.text_input("Payment amount (PKR)", placeholder=major_text(bill["outstanding"]))
            method = choice_select(
                "Payment method",
                PAYMENT_METHODS,
                key=f"bill_payment_method_{bill['id']}_{generation}",
            )
        with right:
            paid_on = st.date_input("Payment date", value=date.today())
            reference = st.text_input("Reference")
        notes = st.text_area("Notes")
        submitted = st.form_submit_button("Record payment", type="primary", icon=":material/payments:")
    if not submitted:
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the payment in PKR, such as 500.00.")
        return
    result, error = save(
        lambda: record_bill_payment(
            bill_id=bill["id"],
            amount=minor,
            payment_date=iso_date(paid_on),
            payment_method=method,
            reference=reference,
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state[f"bill_payment_generation_{bill['id']}"] = generation + 1
    remember_success(f"Payment recorded. {money(result['outstanding'])} remains on this bill.")
    st.rerun()


def _bill_actions(bill: dict) -> None:
    if bill["paid"] == 0:
        if st.button("Delete", key=f"row_delete_bill_{bill['id']}", icon=":material/delete:", width="content"):
            _confirm_delete_bill(bill["id"], bill["bill_number"])
        return
    blocked_action("Deletion unavailable. This bill has payments, so the payment history stays.")


def _bill_row(bill: dict) -> dict[str, str]:
    return {
        "bill": bill["bill_number"],
        "vendor": bill["vendor_name"],
        "due": bill["due_date"],
        "total": money(bill["total_amount"]),
        "paid": money(bill["paid"]),
        "remaining": money(bill["outstanding"]),
        "status": bill["status"],
    }
