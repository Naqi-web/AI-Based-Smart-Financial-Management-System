"""SQLite foundation for local financial records."""

from database.connection import connect
from database.initialization import initialize_database

__all__ = ["connect", "initialize_database"]
