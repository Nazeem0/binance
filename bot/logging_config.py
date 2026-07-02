"""Logging configuration for trading_bot.

Sets up a dual-handler logger:
  • RotatingFileHandler → logs/trading_bot.log  (DEBUG level, 5 MB per file, 3 backups)
  • StreamHandler       → stderr                (INFO level)

Secrets and signatures are redacted by a custom logging filter so they
never appear in log output — even at DEBUG level.
"""

from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler

# ---------------------------------------------------------------------------
# Redaction filter
# ---------------------------------------------------------------------------

_SENSITIVE_PATTERNS: list[re.Pattern[str]] = [
    # Query-string parameters
    re.compile(r"(signature=)[^&\s]+", re.IGNORECASE),
    re.compile(r"(apiSecret=)[^&\s]+", re.IGNORECASE),
    # Header values
    re.compile(r"(X-MBX-APIKEY:\s*)\S+", re.IGNORECASE),
    # JSON-like keys
    re.compile(r'("(?:api_?secret|signature)":\s*")[^"]+(")', re.IGNORECASE),
]


class _SecretRedactionFilter(logging.Filter):
    """Scrub sensitive values from log records *before* they reach any handler."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            for pattern in _SENSITIVE_PATTERNS:
                record.msg = pattern.sub(r"\g<1>[REDACTED]", record.msg)
        # Always let the record through — we only mutate, never suppress.
        return True


# ---------------------------------------------------------------------------
# Public setup helper
# ---------------------------------------------------------------------------

_LOG_DIR = os.path.join("logs")
_LOG_FILE = os.path.join(_LOG_DIR, "trading_bot.log")
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_BACKUP_COUNT = 3
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging() -> logging.Logger:
    """Configure and return the root ``trading_bot`` logger.

    Safe to call multiple times — handlers are only added on the first
    invocation.
    """
    logger = logging.getLogger("trading_bot")

    # Guard against duplicate handlers on repeated calls.
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(_FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    redaction_filter = _SecretRedactionFilter()

    # --- File handler (DEBUG) ------------------------------------------------
    os.makedirs(_LOG_DIR, exist_ok=True)
    file_handler = RotatingFileHandler(
        _LOG_FILE,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redaction_filter)

    # --- Console handler (INFO) ----------------------------------------------
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redaction_filter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
