#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Scan a Python project root for candidate data/asset directories."""

import fnmatch
from pathlib import Path
from typing import Any, Dict, List

from unifypy.utils.paths import calculate_path_size, format_bytes


class ProjectScanner:
    """Identify non-virtualenv, non-cache subdirectories suitable for PyInstaller add_data."""

    EXCLUDED_DIRS = {
        "__pycache__",
        ".git",
        ".venv",
        "venv",
        "env",
        ".env",
        "node_modules",
        ".idea",
        ".vscode",
        ".pytest_cache",
        "build",
        "dist",
        "installer",
        ".DS_Store",
        ".eggs",
        "*.egg-info",
        ".tox",
        ".mypy_cache",
        ".ruff_cache",
        "htmlcov",
        ".coverage",
        ".cache",
        "tmp",
        "temp",
        ".github",
        ".gitlab",
        ".svn",
        ".hg",
        ".unifypy",
        ".unifypy_rollback",
    }

    COMMON_DATA_DIRS = {
        "assets",
        "resources",
        "data",
        "static",
        "public",
        "models",
        "libs",
        "config",
        "templates",
        "locale",
        "i18n",
        "translations",
        "media",
        "images",
        "sounds",
        "fonts",
    }

    @classmethod
    def scan_directories(cls, project_dir: Path) -> List[Dict[str, Any]]:
        directories: List[Dict[str, Any]] = []
        try:
            entries = sorted(project_dir.iterdir())
        except OSError:
            return directories

        for item in entries:
            if not item.is_dir() or cls._should_exclude(item.name):
                continue

            is_recommended = item.name in cls.COMMON_DATA_DIRS
            directories.append(
                {
                    "value": item.name,
                    "label": f"{item.name}{' (推荐)' if is_recommended else ''}",
                    "hint": cls._summarize_directory(item),
                    "checked": is_recommended,
                }
            )
        return directories

    @classmethod
    def _should_exclude(cls, dir_name: str) -> bool:
        if dir_name.startswith(".") or dir_name in cls.EXCLUDED_DIRS:
            return True
        return any(fnmatch.fnmatch(dir_name, pat) for pat in cls.EXCLUDED_DIRS)

    @staticmethod
    def _summarize_directory(dir_path: Path) -> str:
        try:
            file_count = sum(1 for child in dir_path.rglob("*") if child.is_file())
            total_bytes = calculate_path_size(dir_path)
            return f"{file_count} files, {format_bytes(total_bytes)}"
        except OSError:
            return "inaccessible"
