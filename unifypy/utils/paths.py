#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shared path resolution, package asset locations, and size/time formatting."""

import os
from pathlib import Path
from typing import Optional, Tuple

# Package-internal asset roots (works both from source tree and installed wheel).
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent
TEMPLATES_DIR: Path = PACKAGE_ROOT / "templates"
TOOLS_DIR: Path = PACKAGE_ROOT / "tools"
SCHEMAS_DIR: Path = PACKAGE_ROOT / "schemas"
CREATE_DMG_SCRIPT: Path = TOOLS_DIR / "create-dmg" / "create-dmg"


def _has_windows_drive_prefix(path_text: str, platform: Optional[str] = None) -> bool:
    """Return True when leading ``X:`` is a Windows drive letter rather than ``src:dest``."""
    if len(path_text) < 2 or path_text[1] != ":" or not path_text[0].isalpha():
        return False
    if len(path_text) >= 3 and path_text[2] in ("\\", "/"):
        return True
    return platform == "windows" or os.name == "nt"


def split_source_dest(
    mapping_spec: str,
    platform: Optional[str] = None,
) -> Tuple[str, Optional[str], Optional[str]]:
    """Split a PyInstaller ``source:dest`` or ``source;dest`` mapping string.

    Preserves Windows drive letters (e.g. ``C:\\data:data`` or ``C:\\data;data``)
    instead of splitting on the drive colon.

    Returns:
        ``(source, dest, separator)`` where ``dest`` and ``separator`` are
        ``None`` when ``mapping_spec`` is a single path without destination.
    """
    if ";" in mapping_spec:
        source, dest = mapping_spec.split(";", 1)
        return source, dest, ";"

    if ":" in mapping_spec:
        if _has_windows_drive_prefix(mapping_spec, platform=platform):
            sep_index = mapping_spec.find(":", 2)
            if sep_index == -1:
                return mapping_spec, None, None
            return mapping_spec[:sep_index], mapping_spec[sep_index + 1 :], ":"

        source, dest = mapping_spec.split(":", 1)
        return source, dest, ":"

    return mapping_spec, None, None


def resolve_against_project(path_value: str, project_dir: Path) -> Path:
    """Resolve *path_value* relative to *project_dir* unless already absolute."""
    if not path_value:
        return Path()
    candidate = Path(path_value)
    if candidate.is_absolute() or os.path.isabs(path_value):
        return candidate
    return project_dir / candidate


def calculate_path_size(target: Path) -> int:
    """Return size in bytes for a file or recursive total for a directory."""
    if target.is_file():
        return target.stat().st_size
    if target.is_dir():
        total_bytes = 0
        for root, _dirs, files in os.walk(target):
            for filename in files:
                try:
                    total_bytes += os.path.getsize(os.path.join(root, filename))
                except OSError:
                    continue
        return total_bytes
    return 0


def format_bytes(num_bytes: int) -> str:
    """Format byte count into human-readable units (B / KB / MB / GB / TB)."""
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"


def format_duration(seconds: float) -> str:
    """Format elapsed seconds into concise human-readable duration."""
    if seconds < 1.0:
        return f"{seconds * 1000:.0f}ms"
    if seconds < 60.0:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    rem_seconds = seconds % 60
    return f"{minutes}m{rem_seconds:.1f}s"
