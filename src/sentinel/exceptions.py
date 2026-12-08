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


class TrainingError(SentinelError):
    """Raised when a model run cannot be fit or evaluated honestly."""


class WorkflowError(SentinelError):
    """Raised when an investigation action breaks the case lifecycle."""


class DashboardError(SentinelError):
    """Raised when the operations console cannot load measured data."""
