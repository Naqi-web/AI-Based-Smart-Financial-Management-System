"""Optional demo business profile.

Run this module manually when a local profile is useful:

    python -m database.seed

It creates tables if needed, then inserts one profile only when none exists.
It does not add customers, invoices, bills, payments, or transactions.
"""

from pathlib import Path

from database.initialization import initialize_database
from database.repositories.business_repository import create_profile, get_profile


def seed_demo_profile(*, db_path: Path | None = None) -> dict:
    """Create one empty PKR profile, or return the profile that already exists."""
    initialize_database(db_path)
    existing = get_profile(db_path=db_path)
    if existing is not None:
        return existing
    return create_profile(
        business_name="Northwind Studio",
        owner_name="Demo Owner",
        email="hello@northwind.example",
        currency="PKR",
        opening_balance=0,
        db_path=db_path,
    )


if __name__ == "__main__":
    profile = seed_demo_profile()
    print(f"Business profile ready: {profile['business_name']}")
