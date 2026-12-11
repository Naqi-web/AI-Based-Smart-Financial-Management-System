"""Customers, invoices, and customer receipts."""

from datetime import date, timedelta

import streamlit as st

from database.constants import INVOICE_OVERDUE, INVOICE_PAID, INVOICE_PARTIAL, INVOICE_UNPAID
from database.repositories.customer_repository import add_customer, archive_customer, update_customer
from database.repositories.invoice_repository import create_invoice, delete_invoice, update_invoice
from database.repositories.payment_repository import PAYMENT_DELETE_BLOCKED
from database.services.catalog import customer_detail, invoice_detail, list_customer_views, list_invoice_views
from database.services.financial_service import record_customer_payment
from ui.components import (
    action_table,
    blocked_action,
    data_table,
    detail_list,
    page_header,
    pill_tabs,
    section_header,
)
from ui.feedback import remember_success, save, show_flash
from ui.formatting import (
    PAYMENT_METHODS,
    iso_date,
    major_text,
    method_label,
    money,
    parse_amount,
    partial_overdue_note,
)
from ui.widgets import choice_select

_INVOICE_COLUMNS = [
    {"key": "invoice", "label": "Invoice"},
    {"key": "customer", "label": "Customer"},
    {"key": "due", "label": "Due"},
    {"key": "total", "label": "Total", "kind": "amount"},
    {"key": "paid", "label": "Paid", "kind": "amount"},
    {"key": "remaining", "label": "Remaining", "kind": "amount"},
    {"key": "status", "label": "Status", "kind": "badge"},
]

_PAYMENT_COLUMNS = [
    {"key": "date", "label": "Date"},
    {"key": "invoice", "label": "Invoice"},
    {"key": "amount", "label": "Amount", "kind": "amount"},
    {"key": "method", "label": "Method"},
]


def render() -> None:
    """Render customers and the invoices owed by them."""
    if st.session_state.pop("clear_customer_selection", False):
        st.session_state.customer_detail_id = None
    show_flash()
    page_header(
        "Customers",
        "Active customers, the amounts they owe, and the invoices behind those balances.",
        icon="group",
    )
    selected = pill_tabs(
        [
            ("customers", "Customers", ":material/group:"),
            ("invoices", "Invoices", ":material/receipt:"),
        ],
        key="customers_page_tab",
    )
    if selected == "invoices":
        _invoice_browser()
        return

    if st.button("Add Customer", key="add_customer", icon=":material/person_add:", type="primary"):
        _add_customer_dialog()

    search_col, archive_col = st.columns([3, 1], vertical_alignment="bottom")
    with search_col:
        query = st.text_input("Search customers", placeholder="Name, phone, or email")
    with archive_col:
        include_archived = st.checkbox("Include archived", value=False)

    customers, error = save(
        lambda: list_customer_views(query=query, include_archived=include_archived)
    )
    if error:
        st.error(error)
        return
    action_table(
        customers,
        [
            {"key": "name", "label": "Customer"},
            {"key": "phone", "label": "Phone"},
            {"key": "balance", "label": "Outstanding balance", "kind": "amount"},
            {"key": "status", "label": "Status", "kind": "badge"},
        ],
        values=_customer_row,
        render_actions=_customer_actions,
        on_open=_open_customer,
        open_column="name",
        key_prefix="customer",
        empty_title="No customers yet" if not query.strip() else "No matching customers",
        empty_message=(
            "Add a customer to start recording invoices."
            if not query.strip()
            else "Try another name, phone number, or email."
        ),
    )


def _open_customer(customer: dict) -> None:
    _customer_dialog(int(customer["id"]))


@st.dialog("New customer", width="large")
def _add_customer_dialog() -> None:
    generation = st.session_state.get("customer_form_generation", 0)
    st.caption("Name is required. Email is checked when you enter one.")
    with st.form(f"add_customer_form_{generation}"):
        left, right = st.columns(2)
        with left:
            name = st.text_input("Customer name")
            email = st.text_input("Email")
        with right:
            phone = st.text_input("Phone")
            address = st.text_area("Address")
        notes = st.text_area("Notes")
        submitted = st.form_submit_button("Save customer", type="primary", icon=":material/save:")
    if not submitted:
        return
    _customer, error = save(
        lambda: add_customer(
            name=name,
            phone=phone,
            email=email,
            address=address,
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state.customer_form_generation = generation + 1
    remember_success("Customer saved.")
    st.rerun()


@st.dialog("Customer", width="large")
def _customer_dialog(customer_id: int) -> None:
    detail, error = save(lambda: customer_detail(customer_id))
    if error:
        st.error(error)
        return
    customer = detail["customer"]
    with st.container(border=True):
        section_header(customer["name"], "Contact details and what this customer still owes.", icon="person")
        detail_list(
            [
                {"label": "Phone", "note": "Contact number", "value": customer["phone"] or "—"},
                {"label": "Email", "note": "Contact email", "value": customer["email"] or "—"},
                {"label": "Address", "note": "Billing address", "value": customer["address"] or "—"},
                {"label": "Total invoiced", "note": "Sum of invoice totals", "value": money(detail["total_invoiced"])},
                {"label": "Amount paid", "note": "Receipts allocated to invoices", "value": money(detail["total_paid"])},
                {
                    "label": "Outstanding",
                    "note": "Unpaid invoices. This is not available cash.",
                    "value": money(detail["outstanding"]),
                },
                {
                    "label": "Unpaid invoices",
                    "note": "Invoices with a remaining balance",
                    "value": str(detail["unpaid_invoices"]),
                },
            ]
        )
        if customer["notes"]:
            st.caption(customer["notes"])
        if customer["is_active"] == 1 and detail["invoices"]:
            st.caption(
                "This customer has invoices, so they can only be archived. "
                "Invoices and payments stay on record and remain visible here."
            )
        elif customer["is_active"] == 1:
            st.caption(
                "Permanent deletion is not available for customers. "
                "Archive this customer to remove them from the active list."
            )
        else:
            st.caption("This customer is archived. Their invoices and payments remain available here.")
        edit_col, archive_col = st.columns(2)
        with edit_col:
            edit_open = st.checkbox("Edit customer", key=f"edit_customer_{customer['id']}")
        with archive_col:
            if customer["is_active"] == 1 and st.button(
                "Archive customer",
                key=f"archive_{customer['id']}",
                icon=":material/archive:",
            ):
                _confirm_archive(customer["id"], customer["name"])
        if edit_open:
            _edit_customer_form(customer)
        _history_table(
            "Invoices",
            detail["invoices"],
            empty_title="No invoices for this customer",
            empty_message="Create an invoice when this customer owes the business money. An invoice does not add cash.",
            invoice_rows=True,
            key_prefix="customer_invoice",
        )
        section_header("Payment history", "Receipts already allocated to this customer's invoices.")
        data_table(
            [
                {
                    "date": payment["payment_date"],
                    "invoice": payment["invoice_number"],
                    "amount": money(payment["amount"]),
                    "method": method_label(payment["payment_method"]),
                }
                for payment in detail["payments"]
            ],
            _PAYMENT_COLUMNS,
            empty_title="No payments yet",
            empty_message="Payments appear here after a receipt is recorded against an invoice.",
        )


def _edit_customer_form(customer: dict) -> None:
    generation = st.session_state.get(f"customer_edit_generation_{customer['id']}", 0)
    with st.form(f"edit_customer_{customer['id']}_{generation}"):
        left, right = st.columns(2)
        with left:
            name = st.text_input("Customer name", value=customer["name"])
            email = st.text_input("Email", value=customer["email"])
        with right:
            phone = st.text_input("Phone", value=customer["phone"])
            address = st.text_area("Address", value=customer["address"])
        notes = st.text_area("Notes", value=customer["notes"])
        submitted = st.form_submit_button("Update customer", type="primary", icon=":material/save:")
    if not submitted:
        return
    _updated, error = save(
        lambda: update_customer(
            customer["id"],
            name=name,
            phone=phone,
            email=email,
            address=address,
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state[f"customer_edit_generation_{customer['id']}"] = generation + 1
    remember_success("Customer details updated.")
    st.rerun()


@st.dialog("Delete invoice")
def _confirm_delete_invoice(invoice_id: int, invoice_number: str) -> None:
    st.write(
        f"Delete invoice {invoice_number}? It has no payments. "
        "Available cash will not change."
    )
    if st.button("Confirm delete", type="primary", key="confirm_delete_invoice"):
        _deleted, error = save(lambda: delete_invoice(invoice_id))
        if error:
            st.error(error)
            return
        remember_success(f"Invoice {invoice_number} was deleted. Available cash is unchanged.")
        st.session_state.clear_invoice_selection = True
        st.rerun()


@st.dialog("Archive customer")
def _confirm_archive(customer_id: int, name: str) -> None:
    st.write(
        f"Archive {name}? Invoices and payments stay on record. "
        "This customer cannot receive new invoices."
    )
    if st.button("Confirm archive", type="primary", key="confirm_archive_customer"):
        _archived, error = save(lambda: archive_customer(customer_id))
        if error:
            st.error(error)
            return
        remember_success(f"{name} was archived.")
        st.session_state.clear_customer_selection = True
        st.rerun()


def _invoice_browser() -> None:
    if st.session_state.pop("clear_invoice_selection", False):
        st.session_state.invoice_detail_id = None
    if st.button("Add invoice", key="toggle_add_invoice", icon=":material/add:", type="primary"):
        _add_invoice_dialog()

    search_col, status_col = st.columns(2)
    with search_col:
        query = st.text_input("Search invoices", placeholder="Invoice number, customer, or description")
    with status_col:
        status = choice_select(
            "Invoice status",
            (
                (INVOICE_UNPAID, INVOICE_UNPAID),
                (INVOICE_PARTIAL, INVOICE_PARTIAL),
                (INVOICE_PAID, INVOICE_PAID),
                (INVOICE_OVERDUE, INVOICE_OVERDUE),
            ),
            blank="All statuses",
            key="invoice_status_filter",
        )
    st.caption("An overdue invoice with a partial payment is listed as Overdue. The remaining balance is shown beside it.")
    invoices, error = save(lambda: list_invoice_views(query=query, status=status))
    if error:
        st.error(error)
        return
    _history_table(
        "All invoices",
        invoices,
        empty_title="No invoices yet" if not query.strip() and not status else "No matching invoices",
        empty_message="Create an invoice for an active customer. Nothing is added to available cash.",
        invoice_rows=True,
        show_heading=False,
        key_prefix="invoice_list",
    )


def _history_table(title, invoices, *, empty_title, empty_message, invoice_rows, show_heading=True, key_prefix="invoice") -> None:
    if show_heading:
        section_header(title)
    if not invoice_rows:
        return
    action_table(
        invoices,
        _INVOICE_COLUMNS,
        values=_invoice_row,
        render_actions=lambda invoice: _invoice_actions(invoice, key_prefix=key_prefix),
        on_open=_open_invoice,
        open_column="invoice",
        key_prefix=key_prefix,
        empty_title=empty_title,
        empty_message=empty_message,
    )


def _open_invoice(invoice: dict) -> None:
    _invoice_dialog(int(invoice["id"]))


@st.dialog("Invoice", width="large")
def _invoice_dialog(invoice_id: int) -> None:
    detail, error = save(lambda: invoice_detail(invoice_id))
    if error:
        st.error(error)
        return
    _invoice_detail(detail)


def _customer_row(customer: dict) -> dict[str, str]:
    return {
        "name": customer["name"],
        "phone": customer["phone"] or "—",
        "balance": money(customer["outstanding"]),
        "status": customer["display_status"],
    }


def _customer_actions(customer: dict) -> None:
    if customer["is_active"] == 1:
        if st.button("Archive", key=f"row_archive_{customer['id']}", icon=":material/archive:", width="content"):
            _confirm_archive(customer["id"], customer["name"])
        return
    blocked_action("Archived. This customer stays out of the active list. History remains available.")


def _invoice_actions(invoice: dict, *, key_prefix: str) -> None:
    if invoice["paid"] == 0:
        if st.button("Delete", key=f"{key_prefix}_delete_invoice_{invoice['id']}", icon=":material/delete:", width="content"):
            _confirm_delete_invoice(invoice["id"], invoice["invoice_number"])
        return
    blocked_action("Deletion unavailable. This invoice has receipts, so the payment history stays.")


def _invoice_row(invoice: dict) -> dict[str, str]:
    return {
        "invoice": invoice["invoice_number"],
        "customer": invoice.get("customer_name", ""),
        "due": invoice["due_date"],
        "total": money(invoice["total_amount"]),
        "paid": money(invoice["paid"]),
        "remaining": money(invoice["outstanding"]),
        "status": invoice["status"],
    }


@st.dialog("New invoice", width="large")
def _add_invoice_dialog() -> None:
    customers, error = save(lambda: list_customer_views())
    if error:
        st.error(error)
        return
    active = [customer for customer in customers if customer["is_active"] == 1]
    if not active:
        st.info("Add an active customer before creating an invoice.")
        return
    generation = st.session_state.get("invoice_form_generation", 0)
    st.caption("The due date cannot be earlier than the issue date.")
    with st.form(f"add_invoice_form_{generation}"):
        left, right = st.columns(2)
        with left:
            customer_id = st.selectbox(
                "Customer",
                [customer["id"] for customer in active],
                format_func=lambda value: next(customer["name"] for customer in active if customer["id"] == value),
            )
            description = st.text_input("Description")
            issue = st.date_input("Issue date", value=date.today())
        with right:
            invoice_number = st.text_input("Invoice number")
            amount = st.text_input("Total amount (PKR)", placeholder="1500.00")
            due = st.date_input("Due date", value=date.today() + timedelta(days=14))
        notes = st.text_area("Notes")
        submitted = st.form_submit_button("Save invoice", type="primary", icon=":material/save:")
    if not submitted:
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the invoice total in PKR, such as 1500.00.")
        return
    _created, error = save(
        lambda: create_invoice(
            customer_id=int(customer_id),
            invoice_number=invoice_number,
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
    st.session_state.invoice_form_generation = generation + 1
    remember_success("Invoice saved. Available cash is unchanged.")
    st.rerun()


def _invoice_detail(invoice: dict) -> None:
    with st.container(border=True):
        section_header(
            invoice["invoice_number"],
            f"{invoice['customer_name']} · {money(invoice['outstanding'])} remaining",
        )
        note = partial_overdue_note(
            invoice["status"],
            invoice["total_amount"],
            invoice["outstanding"],
            kind="invoice",
        )
        if note:
            st.warning(note)
        detail_list(
            [
                {"label": "Status", "note": "Calculated from payments and the due date", "value": invoice["status"]},
                {"label": "Total", "note": "Amount owed", "value": money(invoice["total_amount"])},
                {"label": "Paid", "note": "Allocated receipts", "value": money(invoice["paid"])},
                {"label": "Remaining", "note": "Total minus payments", "value": money(invoice["outstanding"])},
                {"label": "Issued", "note": "Issue date", "value": invoice["issue_date"]},
                {"label": "Due", "note": "Due date", "value": invoice["due_date"]},
            ]
        )
        if invoice["description"]:
            st.caption(invoice["description"])
        if invoice["paid"] == 0:
            if st.button("Delete invoice", key=f"delete_invoice_{invoice['id']}", icon=":material/delete:"):
                _confirm_delete_invoice(invoice["id"], invoice["invoice_number"])
        else:
            st.info(
                "This invoice has payments, so it cannot be deleted. "
                "The receipts and the income transaction they created stay on record."
            )
        st.caption(PAYMENT_DELETE_BLOCKED)
        if st.checkbox("Edit invoice", key=f"edit_invoice_{invoice['id']}"):
            _edit_invoice_form(invoice)
        if invoice["outstanding"] > 0:
            _payment_form(invoice)
        else:
            st.caption("This invoice is paid. A further receipt would be an overpayment and is not accepted.")
        data_table(
            [
                {
                    "date": payment["payment_date"],
                    "invoice": invoice["invoice_number"],
                    "amount": money(payment["amount"]),
                    "method": method_label(payment["payment_method"]),
                }
                for payment in invoice["payments"]
            ],
            _PAYMENT_COLUMNS,
            empty_title="No receipts for this invoice",
            empty_message="Record a payment when the customer pays some or all of the balance.",
        )


def _edit_invoice_form(invoice: dict) -> None:
    generation = st.session_state.get(f"invoice_edit_generation_{invoice['id']}", 0)
    with st.form(f"edit_invoice_{invoice['id']}_{generation}"):
        left, right = st.columns(2)
        with left:
            description = st.text_input("Description", value=invoice["description"])
            issue = st.date_input("Issue date", value=date.fromisoformat(invoice["issue_date"]))
        with right:
            amount = st.text_input("Total amount (PKR)", value=major_text(invoice["total_amount"]))
            due = st.date_input("Due date", value=date.fromisoformat(invoice["due_date"]))
        notes = st.text_area("Notes", value=invoice["notes"])
        submitted = st.form_submit_button("Update invoice", type="primary", icon=":material/save:")
    if not submitted:
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the invoice total in PKR, such as 1500.00.")
        return
    _updated, error = save(
        lambda: update_invoice(
            invoice["id"],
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
    st.session_state[f"invoice_edit_generation_{invoice['id']}"] = generation + 1
    remember_success("Invoice updated.")
    st.rerun()


def _payment_form(invoice: dict) -> None:
    section_header("Record payment", "A receipt is saved together with one income transaction.", icon="payments")
    generation = st.session_state.get(f"invoice_payment_generation_{invoice['id']}", 0)
    with st.form(f"pay_invoice_{invoice['id']}_{generation}"):
        left, right = st.columns(2)
        with left:
            amount = st.text_input(
                "Payment amount (PKR)",
                placeholder=major_text(invoice["outstanding"]),
            )
            method = choice_select(
                "Payment method",
                PAYMENT_METHODS,
                key=f"invoice_payment_method_{invoice['id']}_{generation}",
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
        lambda: record_customer_payment(
            invoice_id=invoice["id"],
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
    st.session_state[f"invoice_payment_generation_{invoice['id']}"] = generation + 1
    remember_success(f"Payment recorded. {money(result['outstanding'])} remains on this invoice.")
    st.rerun()
