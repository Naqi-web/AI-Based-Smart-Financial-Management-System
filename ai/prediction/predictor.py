"""Apply the KNN model to the business's own open invoices.

Features for a real invoice are built the same way as the fictional records,
from invoices of the same customer that were already settled. The invoice's
own outcome is never used.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ai.history import InvoiceHistory, load_invoice_history
from ai.prediction.model import TrainedModel, default_model, predict_late


@dataclass(frozen=True)
class InvoicePrediction:
    invoice_id: int
    invoice_number: str
    customer_id: int
    customer_name: str
    outstanding: int
    due_date: str
    features: dict
    likely_late: bool
    late_share: float
    history_count: int


def invoice_features(item: InvoiceHistory, history: list[InvoiceHistory], as_of: date) -> tuple[dict, int]:
    """Return the four model inputs for one open invoice, and how many earlier invoices fed them."""
    earlier = [
        other
        for other in history
        if other.customer_id == item.customer_id
        and other.invoice_id != item.invoice_id
        and other.settled_date is not None
        and other.settled_date <= as_of
    ]
    delays = [other.delay_days(as_of) for other in earlier]
    features = {
        "prior_late_count": sum(1 for other in earlier if other.was_late()),
        "avg_prior_delay": round(sum(delays) / len(delays), 1) if delays else 0.0,
        "invoice_amount": item.total_amount / 100,
        "relationship_days": max(0, (item.issue_date - item.customer_since).days),
    }
    return features, len(earlier)


def predict_open_invoices(
    *,
    as_of: date | None = None,
    db_path: Path | None = None,
    model: TrainedModel | None = None,
) -> list[InvoicePrediction]:
    """Predict on-time or late for every open invoice. Nothing is written."""
    today = as_of or date.today()
    trained = model or default_model()
    history = load_invoice_history(as_of=today, db_path=db_path)
    results = []
    for item in history:
        if not item.is_open:
            continue
        features, count = invoice_features(item, history, today)
        likely, share = predict_late(features, trained)
        results.append(
            InvoicePrediction(
                invoice_id=item.invoice_id,
                invoice_number=item.invoice_number,
                customer_id=item.customer_id,
                customer_name=item.customer_name,
                outstanding=item.outstanding,
                due_date=item.due_date.isoformat(),
                features=features,
                likely_late=likely,
                late_share=share,
                history_count=count,
            )
        )
    results.sort(key=lambda p: (-p.late_share, p.due_date, p.invoice_number))
    return results
