"""Business profile records. The database holds one profile."""

from pathlib import Path

from database.connection import IntegrityError, connect
from database.constants import CURRENCY
from database.errors import ConflictError, NotFoundError
from database.repositories._common import as_dict, translate_integrity_error, utc_now
from database.validation import require_email, require_minor_amount, require_text


def create_profile(
    *,
    business_name: str,
    owner_name: str = "",
    phone: str = "",
    email: str = "",
    address: str = "",
    currency: str = CURRENCY,
    opening_balance: int = 0,
    db_path: Path | None = None,
) -> dict:
    """Insert the single business profile."""
    if get_profile(db_path=db_path) is not None:
        raise ConflictError("A business profile already exists.")
    payload = _profile_values(
        business_name=business_name,
        owner_name=owner_name,
        phone=phone,
        email=email,
        address=address,
        currency=currency,
        opening_balance=opening_balance,
    )
    now = utc_now()
    with connect(db_path) as connection:
        try:
            connection.execute(
                """
                INSERT INTO business_profile (
                    id, business_name, owner_name, phone, email, address,
                    currency, opening_balance, created_at, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["business_name"],
                    payload["owner_name"],
                    payload["phone"],
                    payload["email"],
                    payload["address"],
                    payload["currency"],
                    payload["opening_balance"],
                    now,
                    now,
                ),
            )
        except IntegrityError as exc:
            raise translate_integrity_error(exc) from exc
    profile = get_profile(db_path=db_path)
    if profile is None:
        raise NotFoundError("The business profile could not be saved.")
    return profile


def get_profile(*, db_path: Path | None = None, connection=None) -> dict | None:
    """Return the business profile, or None when it has not been created."""
    if connection is not None:
        return _get(connection)
    with connect(db_path) as own:
        return _get(own)


def update_profile(
    *,
    business_name: str | None = None,
    owner_name: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    address: str | None = None,
    currency: str | None = None,
    opening_balance: int | None = None,
    db_path: Path | None = None,
) -> dict:
    """Update the existing business profile."""
    current = get_profile(db_path=db_path)
    if current is None:
        raise NotFoundError("Create a business profile before updating it.")
    payload = _profile_values(
        business_name=current["business_name"] if business_name is None else business_name,
        owner_name=current["owner_name"] if owner_name is None else owner_name,
        phone=current["phone"] if phone is None else phone,
        email=current["email"] if email is None else email,
        address=current["address"] if address is None else address,
        currency=current["currency"] if currency is None else currency,
        opening_balance=current["opening_balance"] if opening_balance is None else opening_balance,
    )
    with connect(db_path) as connection:
        connection.execute(
            """
            UPDATE business_profile
            SET business_name = ?, owner_name = ?, phone = ?, email = ?,
                address = ?, currency = ?, opening_balance = ?, updated_at = ?
            WHERE id = 1
            """,
            (
                payload["business_name"],
                payload["owner_name"],
                payload["phone"],
                payload["email"],
                payload["address"],
                payload["currency"],
                payload["opening_balance"],
                utc_now(),
            ),
        )
    updated = get_profile(db_path=db_path)
    if updated is None:
        raise NotFoundError("The business profile could not be updated.")
    return updated


def _get(connection) -> dict | None:
    row = connection.execute("SELECT * FROM business_profile WHERE id = 1").fetchone()
    return as_dict(row)


def _profile_values(
    *,
    business_name: str,
    owner_name: str,
    phone: str,
    email: str,
    address: str,
    currency: str,
    opening_balance: int,
) -> dict:
    currency_code = require_text(currency, "Currency", max_length=8).upper()
    if currency_code != CURRENCY:
        raise ConflictError("This version stores amounts in PKR only.")
    return {
        "business_name": require_text(business_name, "Business name"),
        "owner_name": require_text(owner_name, "Owner name", required=False),
        "phone": require_text(phone, "Phone", required=False, max_length=40),
        "email": require_email(email),
        "address": require_text(address, "Address", required=False, max_length=300),
        "currency": currency_code,
        "opening_balance": require_minor_amount(opening_balance, allow_zero=True),
    }
