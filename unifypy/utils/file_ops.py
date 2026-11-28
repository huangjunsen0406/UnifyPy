#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Filesystem operations used by build preparation, cleanup, and rollback."""

import shutil
import tempfile
from pathlib import Path

from unifypy.core import logutil
from unifypy.core.platforms import normalize_platform


class FileOperations:
    """Cross-platform directory, temp-folder, and disk-space helpers."""

    def __init__(self):
        self.current_platform: str = normalize_platform()

    def create_temp_dir(self, prefix: str = "unifypy_") -> str:
        return tempfile.mkdtemp(prefix=prefix)

    def cleanup_temp_dir(self, temp_dir: str) -> None:
        target = Path(temp_dir)
        if not target.exists():
            return
        try:
            shutil.rmtree(target)
        except OSError as exc:
            logutil.warn(f"无法完全清理临时目录 {temp_dir}: {exc}")

    def ensure_dir(self, dir_path: str) -> None:
        Path(dir_path).mkdir(parents=True, exist_ok=True)

    def remove_dir(self, dir_path: str) -> None:
        target = Path(dir_path)
        if target.exists():
            shutil.rmtree(target)

    def get_executable_extension(self) -> str:
        return ".exe" if self.current_platform == "windows" else ""

    def check_disk_space(self, path: str, required_mb: int = 100) -> bool:
        """Return True if *path* has at least *required_mb* MB of free space."""
        try:
            free_bytes = shutil.disk_usage(path).free
            return free_bytes >= required_mb * 1024 * 1024
        except OSError:
            return True
