"""CLO 3 rule-based risk detection."""

from datetime import date
from pathlib import Path

from ai.risk_detection import HIGH, LOW, MEDIUM, assess_risk
from ai.risk_detection.rules import CASH_RULES, INVOICE_RULES, cash_facts, infer, invoice_facts
from database.demo_data import load_demo_data
from database.repositories.customer_repository import add_customer
from database.repositories.invoice_repository import create_invoice

TODAY = date(2026, 12, 11)


def test_proposal_example_rule_is_high() -> None:
    facts = invoice_facts(customer_outstanding=10_001 * 100, days_overdue=16, earlier_late=0)
    level, fired = infer(INVOICE_RULES, facts)
    assert level == HIGH
    assert "R1" in [rule.rule_id for rule in fired]


def test_boundaries_are_strictly_greater_than() -> None:
    facts = invoice_facts(customer_outstanding=10_000 * 100, days_overdue=15, earlier_late=0)
    assert facts["A"] is False and facts["B"] is False
    level, _ = infer(INVOICE_RULES, facts)
    assert level == LOW


def test_medium_rules() -> None:
    assert infer(INVOICE_RULES, invoice_facts(customer_outstanding=20_000 * 100, days_overdue=3, earlier_late=0))[0] == MEDIUM
    assert infer(INVOICE_RULES, invoice_facts(customer_outstanding=100, days_overdue=20, earlier_late=0))[0] == MEDIUM
    assert infer(INVOICE_RULES, invoice_facts(customer_outstanding=100, days_overdue=1, earlier_late=2))[0] == MEDIUM
    assert infer(INVOICE_RULES, invoice_facts(customer_outstanding=100, days_overdue=20, earlier_late=2))[0] == HIGH
    assert infer(INVOICE_RULES, invoice_facts(customer_outstanding=100, days_overdue=61, earlier_late=0))[0] == HIGH


def test_cash_rules() -> None:
    base = dict(available=1000, minimum_cash=None, bills_outstanding=500, near_bills_outstanding=0,
                overdue_bill_count=0, receivables=0, overdue_receivables=0)
    assert infer(CASH_RULES, cash_facts(**base))[0] == LOW
    assert infer(CASH_RULES, cash_facts(**{**base, "near_bills_outstanding": 1001}))[0] == HIGH
    assert infer(CASH_RULES, cash_facts(**{**base, "bills_outstanding": 1001}))[0] == MEDIUM
    assert infer(CASH_RULES, cash_facts(**{**base, "bills_outstanding": 1001, "overdue_bill_count": 1}))[0] == HIGH
    assert infer(CASH_RULES, cash_facts(**{**base, "minimum_cash": 2000}))[0] == MEDIUM


def test_database_assessment(ready_db: Path) -> None:
    customer = add_customer(name="Test Buyer", db_path=ready_db)
    create_invoice(customer_id=customer["id"], invoice_number="INV-1", total_amount=12_000 * 100,
                   issue_date="2026-10-01", due_date="2026-11-01", db_path=ready_db)
    report = assess_risk(as_of=TODAY, db_path=ready_db)
    assert report.customers[0].level == HIGH
    assert report.invoices[0].days_overdue == 40
    assert report.counts[HIGH] == 1


def test_demo_data_produces_every_level(ready_db: Path) -> None:
    load_demo_data(today=TODAY, db_path=ready_db)
    report = assess_risk(as_of=TODAY, db_path=ready_db)
    levels = {c.level for c in report.customers}
    assert levels == {HIGH, MEDIUM, LOW}
