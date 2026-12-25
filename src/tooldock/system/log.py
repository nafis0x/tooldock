"""Writes unexpected errors to a local log, without any document text."""

import logging
import traceback
from logging.handlers import RotatingFileHandler

from tooldock.system.paths import data_folder

LOG_NAME = "tooldock.log"


def log_error(where: str, error: BaseException) -> None:
    """Record the error type and code location. Messages are left out: they may quote documents."""
    try:
        frames = traceback.extract_tb(error.__traceback__)
        places = " < ".join(f"{frame.name}:{frame.lineno}" for frame in reversed(frames[-6:]))
        handler = RotatingFileHandler(
            data_folder() / LOG_NAME, maxBytes=500_000, backupCount=1, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        handler.emit(
            logging.LogRecord(
                "tooldock",
                logging.ERROR,
                "",
                0,
                f"{where} {type(error).__name__} {places}",
                (),
                None,
            )
        )
        handler.close()
    except OSError:
        pass  # A failed log must never break the user's request.
