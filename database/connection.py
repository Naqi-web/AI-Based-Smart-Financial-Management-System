"""Database connection management.

The app stores its data in a local SQLite file by default. When a
``DATABASE_URL`` is configured (an environment variable, or a Streamlit
secret), it uses that PostgreSQL database instead, such as a free Supabase
project. That is how the hosted copy on Streamlit Community Cloud keeps its
data between restarts.

Repositories are written once, in SQLite style (``?`` placeholders,
``cursor.lastrowid``, rows readable by name or position). The PostgreSQL
connection below accepts that same style and translates it.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from functools import lru_cache
import os
from pathlib import Path
import sqlite3
import threading

import config.settings as settings

try:  # PostgreSQL support is optional for local use.
    import psycopg2
    import psycopg2.extensions
    import psycopg2.pool
except ImportError:  # pragma: no cover - only when the driver is missing
    psycopg2 = None


IntegrityError: tuple[type[Exception], ...] = (sqlite3.IntegrityError,)
if psycopg2 is not None:
    IntegrityError = (sqlite3.IntegrityError, psycopg2.IntegrityError)


# ---------------------------------------------------------------------------
# Which database to use
# ---------------------------------------------------------------------------

def database_url() -> str | None:
    """Return the PostgreSQL URL when one is configured, otherwise None."""
    return _configured_url()


@lru_cache(maxsize=1)
def _configured_url() -> str | None:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    try:
        import streamlit as st

        if "DATABASE_URL" in st.secrets:
            url = str(st.secrets["DATABASE_URL"]).strip()
    except Exception:
        url = ""
    return url or None


def using_postgres() -> bool:
    """Return True when the app is storing data in PostgreSQL."""
    return bool(database_url())


def resolve_path(db_path: Path | None = None) -> Path:
    """Return the requested SQLite path, or the configured application path."""
    return Path(db_path) if db_path is not None else settings.DATABASE_PATH


# ---------------------------------------------------------------------------
# Opening a transaction
# ---------------------------------------------------------------------------

@contextmanager
def connect(db_path: Path | None = None) -> Iterator:
    """Open one transaction on the configured database.

    The transaction commits when the block finishes, and rolls back when the
    block raises an exception. ``db_path`` only applies to SQLite.
    """
    url = database_url()
    if url:
        with _connect_postgres(url) as connection:
            yield connection
        return
    with _connect_sqlite(db_path) as connection:
        yield connection


@contextmanager
def _connect_sqlite(db_path: Path | None) -> Iterator[sqlite3.Connection]:
    path = resolve_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    started = False
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        started = True
        yield connection
        connection.execute("COMMIT")
    except Exception:
        if started:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


def trigger_names(connection) -> set[str]:
    """Return the names of the safety triggers in the current database."""
    if isinstance(connection, PgConnection):
        result = connection.execute(
            "SELECT DISTINCT trigger_name AS name FROM information_schema.triggers "
            "WHERE trigger_schema = current_schema()"
        )
    else:
        result = connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
    return {row["name"] for row in result}


# ---------------------------------------------------------------------------
# PostgreSQL
# ---------------------------------------------------------------------------

_pools: dict = {}
_pool_lock = threading.Lock()


def _require_driver() -> None:
    if psycopg2 is None:
        raise RuntimeError(
            "DATABASE_URL is set but the PostgreSQL driver is missing. "
            "Install it with: pip install psycopg2-binary"
        )


def _pool(url: str):
    _require_driver()
    with _pool_lock:
        pool = _pools.get(url)
        if pool is None:
            pool = psycopg2.pool.ThreadedConnectionPool(
                1,
                5,
                url,
                connect_timeout=10,
                keepalives=1,
                keepalives_idle=30,
                keepalives_interval=10,
                keepalives_count=3,
                application_name="smartfinance",
            )
            _pools[url] = pool
        return pool


def close_pools() -> None:
    """Close every pooled PostgreSQL connection. Used by tests."""
    with _pool_lock:
        for pool in _pools.values():
            pool.closeall()
        _pools.clear()


def raw_postgres_connection(url: str | None = None):
    """Open a plain psycopg2 connection. Used for schema setup and tests."""
    _require_driver()
    return psycopg2.connect(url or database_url(), connect_timeout=10)


def _borrow(pool):
    """Take a live connection from the pool, replacing ones the server dropped."""
    for _ in range(3):
        raw = pool.getconn()
        if raw.closed:
            pool.putconn(raw, close=True)
            continue
        try:
            with raw.cursor() as cursor:
                cursor.execute("SELECT 1")
            raw.rollback()
            return raw
        except psycopg2.Error:
            pool.putconn(raw, close=True)
    return pool.getconn()


@contextmanager
def _connect_postgres(url: str) -> Iterator["PgConnection"]:
    pool = _pool(url)
    raw = _borrow(pool)
    broken = False
    try:
        yield PgConnection(raw)
        raw.commit()
    except Exception as exc:
        try:
            raw.rollback()
        except Exception:
            broken = True
        if isinstance(exc, (psycopg2.OperationalError, psycopg2.InterfaceError)):
            broken = True
        raise
    finally:
        pool.putconn(raw, close=broken or bool(raw.closed))


def _numeric(value, cursor):
    """Return PostgreSQL NUMERIC (for example SUM of BIGINT) as int when whole."""
    if value is None:
        return None
    number = Decimal(value)
    return int(number) if number == number.to_integral_value() else float(number)


if psycopg2 is not None:
    _NUMERIC = psycopg2.extensions.new_type(psycopg2.extensions.DECIMAL.values, "SF_NUMERIC", _numeric)
    psycopg2.extensions.register_type(_NUMERIC)


class PgRow(dict):
    """A row readable by column name or by position, like ``sqlite3.Row``."""

    __slots__ = ("_values",)

    def __init__(self, columns: list[str], values: tuple):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class PgCursor:
    """The small part of the ``sqlite3.Cursor`` API that repositories use."""

    def __init__(self, cursor, returns_id: bool):
        self._cursor = cursor
        self.rowcount = cursor.rowcount
        self.lastrowid = None
        self._columns = [column.name for column in cursor.description] if cursor.description else []
        self.description = tuple((name,) + (None,) * 6 for name in self._columns) or None
        if returns_id:
            row = self.fetchone()
            self.lastrowid = row["id"] if row is not None else None

    def fetchone(self) -> PgRow | None:
        if not self._columns:
            return None
        values = self._cursor.fetchone()
        return None if values is None else PgRow(self._columns, values)

    def fetchall(self) -> list[PgRow]:
        if not self._columns:
            return []
        return [PgRow(self._columns, values) for values in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class PgConnection:
    """Run SQLite-style statements on a PostgreSQL connection."""

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params=()) -> PgCursor:
        statement, returns_id = translate_sql(sql)
        args = tuple(params or ())
        cursor = self.raw.cursor()
        if _is_write(statement):
            # A savepoint keeps the transaction usable when this statement fails,
            # which matches SQLite, where only the failed statement is undone.
            try:
                cursor.execute("SAVEPOINT sf_statement; " + statement, args)
            except psycopg2.Error:
                with self.raw.cursor() as undo:
                    undo.execute("ROLLBACK TO SAVEPOINT sf_statement")
                raise
        else:
            cursor.execute(statement, args)
        return PgCursor(cursor, returns_id)


def _is_write(statement: str) -> bool:
    words = statement.split(None, 1)
    return bool(words) and words[0].upper() in {"INSERT", "UPDATE", "DELETE"}


@lru_cache(maxsize=512)
def translate_sql(sql: str) -> tuple[str, bool]:
    """Turn one SQLite-style statement into PostgreSQL.

    ``?`` becomes ``%s``, a literal ``%`` is doubled for the driver, ``LIKE``
    becomes the case-insensitive ``ILIKE`` (SQLite's LIKE ignores ASCII case),
    and an INSERT gets ``RETURNING id`` so ``lastrowid`` works.
    """
    out: list[str] = []
    in_quote = False
    index = 0
    length = len(sql)
    while index < length:
        char = sql[index]
        if char == "'":
            in_quote = not in_quote
            out.append(char)
        elif char == "%":
            out.append("%%")
        elif in_quote:
            out.append(char)
        elif char == "?":
            out.append("%s")
        elif (
            sql[index:index + 4].upper() == "LIKE"
            and (index == 0 or not (sql[index - 1].isalnum() or sql[index - 1] == "_"))
            and (index + 4 >= length or not (sql[index + 4].isalnum() or sql[index + 4] == "_"))
        ):
            out.append("ILIKE")
            index += 4
            continue
        else:
            out.append(char)
        index += 1
    statement = "".join(out).strip().rstrip(";")
    upper = statement.upper()
    returns_id = upper.startswith("INSERT") and " RETURNING " not in upper
    if returns_id:
        statement += " RETURNING id"
    return statement, returns_id
