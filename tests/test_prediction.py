"""CLO 4 KNN late-payment prediction."""

from datetime import date
from pathlib import Path

from ai.prediction.dataset import FEATURES, generate_records
from ai.prediction.model import K_CANDIDATES, predict_late, train
from ai.prediction.predictor import predict_open_invoices
from database.demo_data import load_demo_data

TODAY = date(2026, 12, 11)


def test_dataset_is_fictional_sized_and_reproducible() -> None:
    records = generate_records()
    assert 100 <= len(records) <= 200
    assert records == generate_records()
    assert set(FEATURES) <= set(records[0])
    assert {r["late"] for r in records} == {0, 1}
    assert all(r["customer"].startswith("FC-") for r in records)


def test_split_keeps_customers_together_and_reports_metrics() -> None:
    model = train()
    ev = model.evaluation
    assert ev.k in K_CANDIDATES
    assert ev.train_size + ev.test_size == len(generate_records())
    assert ev.train_customers + ev.test_customers == 32
    assert sum(sum(row) for row in ev.confusion) == ev.test_size
    assert 0 <= ev.precision <= 1 and 0 <= ev.recall <= 1
    assert ev.accuracy > ev.baseline_accuracy


def test_history_drives_the_prediction() -> None:
    model = train()
    reliable = {"prior_late_count": 0, "avg_prior_delay": 0, "invoice_amount": 10000, "relationship_days": 120}
    habitual = {"prior_late_count": 4, "avg_prior_delay": 25, "invoice_amount": 50000, "relationship_days": 120}
    assert predict_late(habitual, model)[1] > predict_late(reliable, model)[1]
    assert predict_late(habitual, model)[0] is True


def test_open_invoices_use_only_settled_history(ready_db: Path) -> None:
    load_demo_data(today=TODAY, db_path=ready_db)
    predictions = predict_open_invoices(as_of=TODAY, db_path=ready_db)
    assert len(predictions) == 5
    by_customer = {p.customer_name: p for p in predictions}
    assert by_customer["Crescent Textiles"].likely_late
    assert by_customer["Crescent Textiles"].features["prior_late_count"] == 3
    assert not by_customer["Saba General Store"].likely_late
