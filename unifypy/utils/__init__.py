#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Utility package lazy exports (PEP 562) to keep CLI startup fast and warning-free."""

from typing import TYPE_CHECKING, Any

__all__ = ["ProgressManager", "SilentRunner", "FileOperations", "ToolManager"]

if TYPE_CHECKING:
    from .command_runner import SilentRunner
    from .file_ops import FileOperations
    from .progress import ProgressManager
    from .tool_manager import ToolManager


def __getattr__(name: str) -> Any:
    if name == "ProgressManager":
        from .progress import ProgressManager

        return ProgressManager
    if name == "SilentRunner":
        from .command_runner import SilentRunner

        return SilentRunner
    if name == "FileOperations":
        from .file_ops import FileOperations

        return FileOperations
    if name == "ToolManager":
        from .tool_manager import ToolManager

        return ToolManager
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
