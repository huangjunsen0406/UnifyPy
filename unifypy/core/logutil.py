#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lightweight logging helpers for library modules with optional ProgressManager bridge."""

import logging
from typing import Optional

logger = logging.getLogger("unifypy")

_schema_missing_logged = False


def _has_handlers() -> bool:
    return bool(logger.handlers or logging.getLogger().handlers)


def info(msg: str) -> None:
    if _has_handlers():
        logger.info(msg)
    else:
        print(msg)


def warn(msg: str) -> None:
    if _has_handlers():
        logger.warning(msg)
    else:
        print(f"警告: {msg}")


def error(msg: str) -> None:
    if _has_handlers():
        logger.error(msg)
    else:
        print(f"错误: {msg}")


def debug(msg: str) -> None:
    if _has_handlers():
        logger.debug(msg)
    elif logger.isEnabledFor(logging.DEBUG):
        print(f"调试: {msg}")


def warn_once_schema_missing(msg: Optional[str] = None) -> None:
    """Record once at debug level when optional jsonschema is not installed."""
    global _schema_missing_logged
    if _schema_missing_logged:
        return
    _schema_missing_logged = True
    debug(
        msg
        or "未安装 jsonschema，跳过配置 JSON Schema 校验（可选: pip install unifypy[schema]）"
    )


class ProgressLogHandler(logging.Handler):
    """Bridge ``unifypy`` logger records into an active ``ProgressManager``."""

    def __init__(self, progress_manager) -> None:
        super().__init__(level=logging.INFO)
        self.progress_manager = progress_manager

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        if record.levelno >= logging.WARNING:
            self.progress_manager.warning(msg)
        else:
            self.progress_manager.info(msg)
