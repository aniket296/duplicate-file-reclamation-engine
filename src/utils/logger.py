"""Rotating file logger and thread-safe GUI status queue handler."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import queue
from pathlib import Path
from typing import Optional

from src.utils.config import get_app_log_level, get_log_file


class GuiQueueHandler(logging.Handler):
    """Thread-safe logging handler that pushes formatted records to a queue for GUI display."""

    def __init__(self, log_queue: queue.Queue[str], max_items: int = 500) -> None:
        super().__init__()
        self._queue = log_queue
        self._max_items = max_items

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            if self._queue.qsize() >= self._max_items:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass
            self._queue.put_nowait(msg)
        except Exception:
            self.handleError(record)


_STATUS_QUEUE: queue.Queue[str] = queue.Queue()
_CONFIGURED_LOGGERS: set[str] = set()


def get_status_queue() -> queue.Queue[str]:
    """Return the shared thread-safe queue receiving formatted log messages."""
    return _STATUS_QUEUE


def get_logger(
    name: str = "dup_reclaimer",
    log_file: Optional[Path] = None,
) -> logging.Logger:
    """Return a configured logger writing to the rotating log file and GUI queue."""
    logger = logging.getLogger(name)
    if name in _CONFIGURED_LOGGERS:
        return logger

    level_name = get_app_log_level()
    level = getattr(logging, level_name, logging.INFO)
    logger.setLevel(level)
    logger.propagate = False

    target_file = log_file or get_log_file()
    target_file.parent.mkdir(parents=True, exist_ok=True)

    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = RotatingFileHandler(
        filename=str(target_file),
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    gui_formatter = logging.Formatter("%(levelname)s: %(message)s")
    gui_handler = GuiQueueHandler(_STATUS_QUEUE)
    gui_handler.setLevel(logging.INFO)
    gui_handler.setFormatter(gui_formatter)
    logger.addHandler(gui_handler)

    _CONFIGURED_LOGGERS.add(name)
    return logger
