"""Plain, resilient logging utilities for SoundTune."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from soundtune.utils.constants import LOG_FILE

_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_MAX_BYTES = 1_048_576  # 1 MB
_BACKUP_COUNT = 3
_configured_paths: set[Path] = set()


def _attach_handlers(logger: logging.Logger, log_path: Path) -> None:
    """Attach rotating file handler safely, falling back to stderr if unwritable."""
    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # Avoid adding duplicate handlers for the same logger instance.
    if logger.handlers:
        return

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        _configured_paths.add(log_path)
    except OSError:
        # Never crash if the log directory is not writable.
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)


def get_logger(name: str = "soundtune") -> logging.Logger:
    """Return a configured logger writing human-readable logs to LOG_FILE."""
    logger = logging.getLogger(name)
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)
    logger.propagate = False
    _attach_handlers(logger, LOG_FILE)
    return logger


def log_error(message: str, exc: Exception | None = None) -> None:
    """Log an error message with optional exception details."""
    logger = get_logger("soundtune")
    if exc is not None:
        logger.error("%s: %s", message, exc, exc_info=False)
    else:
        logger.error("%s", message)
