"""Manual cash transactions and money conversion."""

from decimal import Decimal
from pathlib import Path

import pytest

from database.errors import ValidationError
from database.money import format_pkr, from_minor_units, to_minor_units
from database.repositories.business_repository import create_profile
from database.repositories.transaction_repository import get_transaction, list_transactions
from database.services.financial_service import (
    add_manual_expense,
    add_manual_income,
    calculate_available_balance,
    calculate_total_expenses,
    calculate_total_income,
)


def test_currency_conversion_uses_paisa() -> None:
    assert to_minor_units("1500.00") == 150000
    assert to_minor_units(Decimal("1500")) == 150000
    assert from_minor_units(150000) == Decimal("1500.00")
    assert format_pkr(150000) == "PKR 1,500.00"


def test_currency_conversion_rejects_floats_and_extra_precision() -> None:
    with pytest.raises(ValidationError):
        to_minor_units(1500.50)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        to_minor_units("10.005")
    with pytest.raises(ValidationError):
        to_minor_units("-1.00")


def test_income_increases_available_balance_and_expense_decreases_it(ready_db: Path) -> None:
    create_profile(
        business_name="Northwind Studio",
        opening_balance=to_minor_units("100000.00"),
        db_path=ready_db,
    )
    income = add_manual_income(
        category="services",
        amount=to_minor_units("30000.00"),
        transaction_date="2026-12-04",
        description="Retainer",
        db_path=ready_db,
    )
    add_manual_expense(
        category="warehouse_rent",
        amount=to_minor_units("20000.00"),
        transaction_date="2026-12-05",
        description="December rent",
        db_path=ready_db,
    )
    assert get_transaction(income["id"], db_path=ready_db)["transaction_type"] == "income"
    assert calculate_total_income(db_path=ready_db) == to_minor_units("30000.00")
    assert calculate_total_expenses(db_path=ready_db) == to_minor_units("20000.00")
    assert calculate_available_balance(db_path=ready_db) == to_minor_units("110000.00")


def test_opening_balance_is_not_stored_as_income(ready_db: Path) -> None:
    create_profile(
        business_name="Northwind Studio",
        opening_balance=to_minor_units("100000.00"),
        db_path=ready_db,
    )
    assert list_transactions(db_path=ready_db) == []
    assert calculate_total_income(db_path=ready_db) == 0
    assert calculate_available_balance(db_path=ready_db) == to_minor_units("100000.00")


def test_invalid_transaction_type_and_negative_amount_are_rejected(ready_db: Path) -> None:
    with pytest.raises(ValidationError):
        add_manual_income(
            category="services",
            amount=to_minor_units("10.00"),
            transaction_date="2026-12-01",
            db_path=ready_db,
        )
        from database.repositories.transaction_repository import add_transaction

        add_transaction(
            transaction_type="transfer",
            category="services",
            amount=to_minor_units("10.00"),
            transaction_date="2026-12-01",
            db_path=ready_db,
        )
    with pytest.raises(ValidationError):
        add_manual_expense(
            category="other",
            amount=-100,
            transaction_date="2026-12-01",
            db_path=ready_db,
        )


def test_transactions_can_be_filtered_and_searched(ready_db: Path) -> None:
    add_manual_income(
        category="services",
        amount=to_minor_units("400.00"),
        transaction_date="2026-12-02",
        description="Workshop fees",
        db_path=ready_db,
    )
    add_manual_expense(
        category="electricity",
        amount=to_minor_units("80.00"),
        transaction_date="2026-12-18",
        description="City Power",
        reference="MTR-18",
        db_path=ready_db,
    )
    expenses = list_transactions(transaction_type="expense", db_path=ready_db)
    december_start = list_transactions(start_date="2026-12-10", db_path=ready_db)
    found = list_transactions(query="MTR-18", db_path=ready_db)
    assert len(expenses) == 1
    assert expenses[0]["category"] == "electricity"
    assert [row["description"] for row in december_start] == ["City Power"]
    assert found[0]["reference"] == "MTR-18"
