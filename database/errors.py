"""Errors raised by the database layer."""


class DatabaseError(Exception):
    """Base error for database operations."""


class ValidationError(DatabaseError):
    """The supplied values cannot be stored."""


class NotFoundError(DatabaseError):
    """The requested record does not exist."""


class ConflictError(DatabaseError):
    """The change conflicts with an existing record or financial rule."""
