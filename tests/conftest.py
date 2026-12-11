"""Keep automated tests off the application's real database.

By default every test uses a temporary SQLite file, even when a DATABASE_URL
is configured for the app. To run the same tests against an empty PostgreSQL
database instead, set TEST_DATABASE_URL. Every table in that database's
public schema is dropped before each test, so never point it at real data.
"""

import os
from pathlib import Path

import pytest

import database.connection as connection
from database.initialization import forget_initialized, initialize_database

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").strip() or None


def _reset_postgres(url: str) -> None:
    connection.close_pools()
    forget_initialized()
    raw = connection.raw_postgres_connection(url)
    try:
        with raw, raw.cursor() as cursor:
            cursor.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    finally:
        raw.close()


@pytest.fixture(autouse=True)
def isolate_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every default database path at a temporary file."""
    path = tmp_path / "finance.db"
    monkeypatch.setattr("config.settings.DATABASE_PATH", path)
    monkeypatch.setattr(connection, "database_url", lambda: TEST_DATABASE_URL)
    if TEST_DATABASE_URL:
        _reset_postgres(TEST_DATABASE_URL)
    return path


@pytest.fixture
def ready_db(isolate_database: Path) -> Path:
    """Return a temporary database that already has the schema."""
    initialize_database(isolate_database)
    return isolate_database
