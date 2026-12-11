"""CLO 5 keyword financial assistant."""

from datetime import date
from pathlib import Path

import pytest

from ai.assistant import answer, classify
from ai.assistant.assistant import detect_period
from database.demo_data import load_demo_data

TODAY = date(2026, 12, 11)


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("What is my available balance?", "balance"),
        ("How much did I spend this month?", "expenses"),
        ("What is my total income?", "income"),
        ("Which bills are pending?", "pending_bills"),
        ("Which bills are due soon?", "due_soon"),
        ("Do I have overdue bills?", "overdue_bills"),
        ("Which customer payments are overdue?", "overdue_payments"),
        ("How much do customers owe in total?", "receivables"),
        ("What is my net cash flow?", "profit"),
        ("Which customers are high risk?", "risk"),
        ("Who is likely to pay late?", "prediction"),
        ("hello", "greeting"),
    ],
)
def test_keyword_classification(question: str, intent: str) -> None:
    assert classify(question)[0] == intent


def test_periods() -> None:
    assert detect_period("spend this month") == "this_month"
    assert detect_period("income last month") == "last_month"
    assert detect_period("monthly expenses") == "this_month"
    assert detect_period("income") == "all"


def test_unknown_question_gets_eliza_style_fallback(ready_db: Path) -> None:
    reply = answer("what is the weather like", today=TODAY, db_path=ready_db)
    assert reply.intent == "unknown"
    assert "Try:" in reply.text


def test_answers_use_stored_figures(ready_db: Path) -> None:
    load_demo_data(today=TODAY, db_path=ready_db)
    assert "PKR 377,500.00" in answer("What is my available balance?", today=TODAY, db_path=ready_db).text
    assert "PKR 10,500.00" in answer("How much did I spend this month?", today=TODAY, db_path=ready_db).text
    assert "1 bill is overdue" in answer("Do I have overdue bills?", today=TODAY, db_path=ready_db).text
    customer = answer("How much does Crescent owe?", today=TODAY, db_path=ready_db)
    assert customer.intent == "customer_balance"
    assert "PKR 38,000.00" in customer.text
    assert "Crescent Textiles" in answer("Which customers are high risk?", today=TODAY, db_path=ready_db).text


def test_empty_workspace_answers_without_errors(ready_db: Path) -> None:
    for question in ("pending bills", "overdue bills", "who owes me", "biggest expense", "risk", "predict late"):
        assert answer(question, today=TODAY, db_path=ready_db).text
