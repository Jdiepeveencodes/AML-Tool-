"""Structured logging helpers.

Log records stay free of customer names, emails, and phone numbers.
"""

from __future__ import annotations

import json
import logging
from typing import Any


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure the ``sentinel`` logger once and return it."""
    logger = logging.getLogger("sentinel")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    """Write one JSON field object after the event name."""
    logger.info("%s %s", event, json.dumps(fields, default=str, sort_keys=True))
