"""Errors raised by TrimToken. Messages are safe to print after redaction."""


class TrimTokenError(Exception):
    """Base class for errors the CLI reports without a traceback."""


class ConfigError(TrimTokenError):
    """The command line, environment, or price table is incomplete."""


class BudgetExceeded(TrimTokenError):
    """The next call's worst case would pass the spend cap."""


class ChecksumError(TrimTokenError):
    """A downloaded model file did not match the expected sha256."""


class ArchitectError(TrimTokenError):
    """The architect model call failed."""


class LanguageError(TrimTokenError):
    """The requested language backend is not registered."""
