"""Manual income and expenses, plus the cash movements created by payments."""

from datetime import date

import streamlit as st

from database.repositories.transaction_repository import (
    LINKED_TRANSACTION_DELETE_MESSAGE,
    delete_transaction,
    update_transaction,
)
from database.services.catalog import list_transaction_views
from database.services.financial_service import add_manual_expense, add_manual_income
from ui.components import action_table, blocked_action, detail_list, page_header, pill_tabs, section_header
from ui.feedback import remember_success, save, show_flash
from ui.formatting import (
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    PAYMENT_METHODS,
    RECEIPT_CATEGORY,
    category_label,
    iso_date,
    major_text,
    method_label,
    money,
    parse_amount,
)
from ui.widgets import choice_select

_COLUMNS = [
    {"key": "date", "label": "Date"},
    {"key": "description", "label": "Description", "wrap": "true"},
    {"key": "type", "label": "Type", "kind": "badge"},
    {"key": "category", "label": "Category"},
    {"key": "amount", "label": "Amount", "kind": "amount"},
]


def render() -> None:
    """Render the cash ledger."""
    if st.session_state.pop("clear_transaction_selection", False):
        st.session_state.transaction_detail_id = None
    show_flash()
    clicked = page_header(
        "Transactions",
        "Income increases available cash. Expenses decrease it. Each row is stored once.",
        icon="receipt_long",
        action_label="Add Transaction",
        action_icon=":material/add:",
        action_key="add_transaction",
    )
    if clicked:
        _add_transaction_dialog()

    view = pill_tabs(
        [
            ("all", "All", ":material/receipt_long:"),
            ("income", "Income", ":material/trending_up:"),
            ("expense", "Expense", ":material/trending_down:"),
        ],
        key="transaction_view",
    )
    txn_type = {"all": "All types", "income": "Income", "expense": "Expense"}[view]
    search_col, category_col = st.columns(2)
    with search_col:
        query = st.text_input("Search transactions", placeholder="Description, category, or reference")
    with category_col:
        category = choice_select(
            "Category",
            _categories_for(txn_type),
            blank="All categories",
            key=f"transaction_category_filter_{txn_type}",
        )
    use_dates = st.checkbox("Filter by date", value=False)
    start_date = end_date = None
    if use_dates:
        start_col, end_col = st.columns(2)
        with start_col:
            start_date = st.date_input("From", value=date.today().replace(day=1))
        with end_col:
            end_date = st.date_input("To", value=date.today())
        if end_date < start_date:
            st.error("The end date cannot be earlier than the start date.")
            return

    type_value = None if txn_type == "All types" else txn_type.lower()
    transactions, error = save(
        lambda: list_transaction_views(
            transaction_type=type_value,
            category=category or None,
            start_date=iso_date(start_date) if start_date else None,
            end_date=iso_date(end_date) if end_date else None,
            query=query or None,
        )
    )
    if error:
        st.error(error)
        return
    action_table(
        transactions,
        _COLUMNS,
        values=_transaction_row,
        render_actions=_transaction_actions,
        on_open=_open_transaction,
        open_column="description",
        key_prefix="transaction",
        empty_title="No transactions yet" if not query.strip() else "No matching transactions",
        empty_message="Add income or an expense, or record a customer or bill payment.",
    )


def _open_transaction(transaction: dict) -> None:
    _transaction_dialog(int(transaction["id"]))


@st.dialog("New transaction", width="large")
def _add_transaction_dialog() -> None:
    txn_type = st.selectbox("Type", ["Income", "Expense"], key="new_transaction_type")
    categories = INCOME_CATEGORIES if txn_type == "Income" else EXPENSE_CATEGORIES
    generation = st.session_state.get("transaction_form_generation", 0)
    st.caption("Enter the amount in PKR, such as 1500.00. It is stored in paisa.")
    with st.form(f"add_transaction_form_{generation}"):
        left, right = st.columns(2)
        with left:
            category = choice_select("Category", categories, key=f"new_txn_category_{txn_type}_{generation}")
            description = st.text_input("Description")
            method = choice_select(
                "Payment method",
                PAYMENT_METHODS,
                blank="Not specified",
                key=f"new_txn_method_{generation}",
            )
        with right:
            amount = st.text_input("Amount (PKR)", placeholder="1500.00")
            txn_date = st.date_input("Transaction date", value=date.today())
            reference = st.text_input("Reference")
        notes = st.text_area("Notes")
        submitted = st.form_submit_button("Save transaction", type="primary", icon=":material/save:")
    if not submitted:
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the amount in PKR, such as 1500.00.")
        return
    recorder = add_manual_income if txn_type == "Income" else add_manual_expense
    _created, error = save(
        lambda: recorder(
            category=category,
            description=description,
            amount=minor,
            transaction_date=iso_date(txn_date),
            payment_method=method,
            reference=reference,
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state.transaction_form_generation = generation + 1
    remember_success(f"{txn_type} saved.")
    st.rerun()


@st.dialog("Transaction", width="large")
def _transaction_dialog(transaction_id: int) -> None:
    transactions, error = save(lambda: list_transaction_views())
    if error:
        st.error(error)
        return
    selected = next((item for item in transactions if item["id"] == transaction_id), None)
    if selected is None:
        st.error("This transaction is no longer available.")
        return
    _transaction_detail(selected)
    if selected["editable"] and st.session_state.get("editing_transaction_id") == selected["id"]:
        section_header("Edit transaction", selected["description"] or category_label(selected["category"]), icon="edit")
        _edit_transaction_form(selected)


def _transaction_detail(transaction: dict) -> None:
    with st.container(border=True):
        section_header(
            transaction["description"] or category_label(transaction["category"]),
            transaction["transaction_date"],
            icon="receipt_long",
        )
        detail_list(
            [
                {"label": "Type", "note": "Direction of cash", "value": transaction["transaction_type"].capitalize()},
                {"label": "Category", "note": "How this movement is grouped", "value": category_label(transaction["category"])},
                {"label": "Amount", "note": "Stored in paisa", "value": money(transaction["amount"])},
                {"label": "Method", "note": "Payment method", "value": method_label(transaction["payment_method"])},
                {"label": "Reference", "note": "Optional reference", "value": transaction["reference"] or "—"},
            ]
        )
        if transaction["notes"]:
            st.caption(transaction["notes"])
        if transaction["editable"]:
            st.caption("Use Edit or Delete in the Actions column. This entry is not linked to a payment.")
        else:
            st.info(LINKED_TRANSACTION_DELETE_MESSAGE)


@st.dialog("Delete transaction")
def _confirm_delete_transaction(transaction: dict) -> None:
    label = transaction["description"] or category_label(transaction["category"])
    st.write(
        f"Delete {label} ({money(transaction['amount'])})? "
        "Available cash will be recalculated without this entry."
    )
    if st.button("Confirm delete", type="primary", key="confirm_delete_transaction"):
        deleted, error = save(lambda: delete_transaction(transaction["id"]))
        if error:
            st.error(error)
            return
        direction = "Income" if deleted["transaction_type"] == "income" else "Expense"
        remember_success(f"{direction} of {money(deleted['amount'])} was deleted.")
        st.session_state.clear_transaction_selection = True
        st.rerun()


def _edit_transaction_form(transaction: dict) -> None:
    current_type = "Income" if transaction["transaction_type"] == "income" else "Expense"
    txn_type = st.selectbox(
        "Type",
        ["Income", "Expense"],
        index=0 if current_type == "Income" else 1,
        key=f"edit_txn_type_{transaction['id']}",
    )
    categories = INCOME_CATEGORIES if txn_type == "Income" else EXPENSE_CATEGORIES
    generation = st.session_state.get(f"transaction_edit_generation_{transaction['id']}", 0)
    with st.form(f"edit_transaction_{transaction['id']}_{generation}"):
        left, right = st.columns(2)
        with left:
            category = choice_select(
                "Category",
                categories,
                selected=transaction["category"] if transaction["category"] in {key for key, _label in categories} else None,
                key=f"edit_txn_category_{transaction['id']}_{txn_type}_{generation}",
            )
            description = st.text_input("Description", value=transaction["description"])
            method = choice_select(
                "Payment method",
                PAYMENT_METHODS,
                blank="Not specified",
                selected=transaction["payment_method"],
                key=f"edit_txn_method_{transaction['id']}_{generation}",
            )
        with right:
            amount = st.text_input("Amount (PKR)", value=major_text(transaction["amount"]))
            txn_date = st.date_input("Transaction date", value=date.fromisoformat(transaction["transaction_date"]))
            reference = st.text_input("Reference", value=transaction["reference"])
        notes = st.text_area("Notes", value=transaction["notes"])
        submitted = st.form_submit_button("Update transaction", type="primary", icon=":material/save:")
    if not submitted:
        return
    allowed = {key for key, _label in categories}
    if category not in allowed:
        st.error("Choose a category that matches the transaction type.")
        return
    try:
        minor = parse_amount(amount)
    except Exception as exc:
        from database.errors import DatabaseError

        st.error(str(exc) if isinstance(exc, DatabaseError) else "Enter the amount in PKR, such as 1500.00.")
        return
    _updated, error = save(
        lambda: update_transaction(
            transaction["id"],
            transaction_type=txn_type.lower(),
            category=category,
            description=description,
            amount=minor,
            transaction_date=iso_date(txn_date),
            payment_method=method,
            reference=reference,
            notes=notes,
        )
    )
    if error:
        st.error(error)
        return
    st.session_state[f"transaction_edit_generation_{transaction['id']}"] = generation + 1
    remember_success("Transaction updated.")
    st.rerun()


def _transaction_actions(transaction: dict) -> None:
    if not transaction["editable"]:
        blocked_action(
            "Deletion unavailable. This transaction belongs to a customer receipt or bill payment."
        )
        return
    with st.container(horizontal=True, gap="xsmall", vertical_alignment="center", width="content"):
        if st.button("Edit", key=f"row_edit_txn_{transaction['id']}", icon=":material/edit:", width="content"):
            st.session_state.editing_transaction_id = transaction["id"]
            _transaction_dialog(int(transaction["id"]))
        if st.button("Delete", key=f"row_delete_txn_{transaction['id']}", icon=":material/delete:", width="content"):
            _confirm_delete_transaction(transaction)


def _transaction_row(transaction: dict) -> dict[str, str]:
    return {
        "date": transaction["transaction_date"],
        "description": transaction["description"] or category_label(transaction["category"]),
        "type": transaction["transaction_type"].capitalize(),
        "category": category_label(transaction["category"]),
        "amount": money(transaction["amount"]),
    }


def _categories_for(txn_type: str) -> tuple[tuple[str, str], ...]:
    if txn_type == "Income":
        return (*INCOME_CATEGORIES, RECEIPT_CATEGORY)
    if txn_type == "Expense":
        return EXPENSE_CATEGORIES
    return (*INCOME_CATEGORIES, RECEIPT_CATEGORY, *EXPENSE_CATEGORIES)
