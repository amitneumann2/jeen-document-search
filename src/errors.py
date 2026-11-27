"""Custom exceptions.

Every expected failure raises a subclass of AppError. The entry-point scripts catch
AppError, print its message and exit with a non-zero code, so the user sees a clear
message instead of a raw traceback.
"""


class AppError(Exception):
    """Base class for all expected, user-facing errors."""


class ConfigError(AppError):
    """A required environment variable is missing."""


class ExtractionError(AppError):
    """The input file is missing, unsupported, or has no extractable text."""


class EmbeddingError(AppError):
    """The Gemini embedding call failed after all retries."""


class DatabaseError(AppError):
    """The database could not be reached or a query failed."""


class NoResultsError(AppError):
    """A search returned nothing (empty table, or nothing above the score threshold)."""
