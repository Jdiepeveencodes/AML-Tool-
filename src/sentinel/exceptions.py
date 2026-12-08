"""Project-specific exceptions."""


class SentinelError(Exception):
    """Base error for Sentinel configuration, generation, and validation."""


class ConfigError(SentinelError):
    """Raised when configuration is missing or inconsistent."""


class GenerationError(SentinelError):
    """Raised when synthetic generation cannot satisfy its constraints."""


class DataValidationError(SentinelError):
    """Raised when a generated dataset fails integrity checks."""


class AnalysisError(SentinelError):
    """Raised when exploratory analysis cannot read a usable book."""
