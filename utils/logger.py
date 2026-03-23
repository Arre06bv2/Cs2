"""
Logging utilities for the CS2 bot.
"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler


def setup_logger(
    name: str = "cs2bot",
    level: str = "INFO",
    log_file: str | None = None,
    max_bytes: int = 5_242_880,
    backup_count: int = 3,
) -> logging.Logger:
    """
    Create and return a configured logger.

    Parameters
    ----------
    name:
        Logger name (used as the root namespace).
    level:
        Logging level string: DEBUG, INFO, WARNING, ERROR.
    log_file:
        Optional path to a rotating log file. If *None* only the
        console handler is attached.
    max_bytes:
        Maximum size of each log file before rotation.
    backup_count:
        Number of old log files to keep.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    logger = logging.getLogger(name)
    logger.setLevel(numeric_level)

    # Avoid adding duplicate handlers if the function is called multiple times.
    if logger.handlers:
        return logger

    fmt = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(numeric_level)
    console.setFormatter(fmt)
    logger.addHandler(console)

    # Optional file handler
    if log_file:
        os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)

    return logger
