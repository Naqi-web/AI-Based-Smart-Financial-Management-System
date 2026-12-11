"""Fictional labelled payment history for the CLO 4 KNN model.

Every record is invented. No real customer appears here. The generator is
seeded, so the same 160-ish records are produced on every machine, and the
evaluation numbers in the report can be reproduced.

Each record describes one invoice using only facts known *before* its outcome:

* ``prior_late_count``  how many of the customer's earlier invoices were paid late
* ``avg_prior_delay``   average days late across the customer's earlier invoices
* ``invoice_amount``    the invoice amount in PKR
* ``relationship_days`` days between the customer's first invoice and this one

The label ``late`` is 1 when the invoice was paid after its due date, else 0.
The invoice's own eventual delay is never an input, because it is the outcome.

Run ``python -m ai.prediction.dataset`` to write the records to
``ai/prediction/data/payment_history.csv`` for inspection.
"""

import csv
import random
from pathlib import Path

FEATURES = ("prior_late_count", "avg_prior_delay", "invoice_amount", "relationship_days")
TARGET = "late"
SEED = 42
CUSTOMER_COUNT = 32
CSV_PATH = Path(__file__).resolve().parent / "data" / "payment_history.csv"

# Behaviour profiles: (share of customers, base chance of paying late, typical delay days)
_PROFILES = (
    ("reliable", 0.45, 0.08, 4),
    ("occasional", 0.30, 0.35, 10),
    ("habitual", 0.25, 0.75, 22),
)


def generate_records(seed: int = SEED) -> list[dict]:
    """Return the fictional history, one dict per invoice, grouped by customer."""
    rng = random.Random(seed)
    records: list[dict] = []
    for number in range(1, CUSTOMER_COUNT + 1):
        profile = _pick_profile(rng)
        _name, _share, base_late, typical_delay = profile
        invoice_count = rng.randint(4, 7)
        day = 0
        delays: list[int] = []
        for _ in range(invoice_count):
            amount = rng.choice((5, 8, 12, 15, 20, 25, 35, 50, 75)) * 1000
            prior_late = sum(1 for d in delays if d > 0)
            avg_delay = round(sum(delays) / len(delays), 1) if delays else 0.0
            chance = base_late + (0.10 if amount >= 35000 else 0.0) + (0.05 * min(prior_late, 3))
            chance = min(max(chance, 0.02), 0.95)
            late = rng.random() < chance
            delay = max(1, int(rng.gauss(typical_delay, typical_delay / 2))) if late else 0
            records.append(
                {
                    "customer": f"FC-{number:03d}",
                    "prior_late_count": prior_late,
                    "avg_prior_delay": avg_delay,
                    "invoice_amount": amount,
                    "relationship_days": day,
                    TARGET: int(late),
                }
            )
            delays.append(delay)
            day += rng.randint(20, 45)
    return records


def write_csv(path: Path = CSV_PATH, seed: int = SEED) -> Path:
    """Write the records so the team can open them in a spreadsheet."""
    records = generate_records(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["customer", *FEATURES, TARGET])
        writer.writeheader()
        writer.writerows(records)
    return path


def _pick_profile(rng: random.Random) -> tuple:
    roll = rng.random()
    total = 0.0
    for profile in _PROFILES:
        total += profile[1]
        if roll < total:
            return profile
    return _PROFILES[-1]


if __name__ == "__main__":
    written = write_csv()
    print(f"Wrote {len(generate_records())} fictional records to {written}")
