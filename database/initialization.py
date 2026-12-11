"""Create the database tables without touching existing rows."""

from pathlib import Path
import sqlite3
import threading

import database.connection as db_connection
from database.connection import raw_postgres_connection, resolve_path

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
POSTGRES_SCHEMA_PATH = Path(__file__).resolve().parent / "schema_postgres.sql"

_ready_urls: set[str] = set()
_ready_lock = threading.Lock()


def initialize_database(db_path: Path | None = None) -> Path:
    """Create the tables when they are missing.

    Uses PostgreSQL when DATABASE_URL is configured, otherwise the SQLite file.
    Running this again leaves existing rows in place.
    """
    url = db_connection.database_url()
    if url:
        _initialize_postgres(url)
        return resolve_path(db_path)
    return _initialize_sqlite(db_path)


def _initialize_sqlite(db_path: Path | None) -> Path:
    path = resolve_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    script = SCHEMA_PATH.read_text(encoding="utf-8")
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(script)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            """
            INSERT INTO maintenance_state (id, allow_reset) VALUES (1, 0)
            ON CONFLICT(id) DO UPDATE SET allow_reset = 0
            """
        )
    finally:
        connection.close()
    return path


def _initialize_postgres(url: str) -> None:
    """Create the PostgreSQL tables once per app process.

    Streamlit runs the app script on every click, so the schema is only applied
    the first time. A lock keeps two app processes from applying it at once.
    """
    with _ready_lock:
        if url in _ready_urls:
            return
        script = POSTGRES_SCHEMA_PATH.read_text(encoding="utf-8")
        connection = raw_postgres_connection(url)
        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(724501)")
                    cursor.execute(script)
                    cursor.execute(
                        """
                        INSERT INTO maintenance_state (id, allow_reset) VALUES (1, 0)
                        ON CONFLICT (id) DO UPDATE SET allow_reset = 0
                        """
                    )
        finally:
            connection.close()
        _ready_urls.add(url)


def forget_initialized() -> None:
    """Make the next call apply the PostgreSQL schema again. Used by tests."""
    with _ready_lock:
        _ready_urls.clear()
