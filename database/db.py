"""Database access entry points.

Connection handling lives in database.connection. Schema creation lives in
database.initialization. This module keeps the Phase 0 import path available.
"""

from database.connection import connect
from database.initialization import initialize_database

__all__ = ["connect", "initialize_database"]
