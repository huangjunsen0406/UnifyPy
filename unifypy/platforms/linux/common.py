#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shared Linux packaging helpers (payload staging, launcher scripts, .desktop entries)."""

import os
import shutil
from pathlib import Path
from typing import Any, Optional


def detect_main_executable(source_path: Path, app_name: str) -> str:
    """Locate the primary executable filename inside *source_path* (preserves on-disk case)."""
    if source_path.is_file():
        return source_path.name

    files = [item for item in source_path.iterdir() if item.is_file()]
    for item in files:
        if item.name == app_name:
            return item.name

    lowered = app_name.lower()
    for item in files:
        if item.name.lower() == lowered:
            return item.name

    for item in files:
        if os.access(item, os.X_OK):
            return item.name

    return app_name


def copy_application_payload(
    source_path: Path,
    target_dir: Path,
    executable_name: Optional[str] = None,
    *,
    preserve_symlinks: bool = False,
) -> str:
    """Copy a PyInstaller onefile binary or onedir bundle into *target_dir*.

    Returns the resolved main executable filename inside *target_dir*.
    """
    target_dir.mkdir(parents=True, exist_ok=True)

    if source_path.is_file():
        dest_name = executable_name or source_path.name
        dest_file = target_dir / dest_name
        shutil.copy2(source_path, dest_file)
        dest_file.chmod(0o755)
        return dest_name

    resolved_exe = executable_name or detect_main_executable(source_path, target_dir.name)
    for item in source_path.iterdir():
        dest_item = target_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest_item, symlinks=preserve_symlinks)
        else:
            shutil.copy2(item, dest_item)
            if item.name == resolved_exe or os.access(item, os.X_OK):
                dest_item.chmod(0o755)

    return resolved_exe


def render_launcher_script(install_dir: str, executable_name: str) -> str:
    """Render a POSIX bash wrapper exporting PyInstaller ``_internal`` library path."""
    return (
        "#!/bin/bash\n"
        f'APP_DIR="{install_dir}"\n'
        'export LD_LIBRARY_PATH="$APP_DIR/_internal:${LD_LIBRARY_PATH}"\n'
        'cd "$APP_DIR" || exit 1\n'
        f'exec "$APP_DIR/{executable_name}" "$@"\n'
    )


def render_desktop_entry(
    *,
    display_name: str,
    exec_command: str,
    icon_name: str,
    comment: str,
    categories: Any = "Utility;",
    terminal: bool = False,
    working_dir: Optional[str] = None,
    version: Optional[str] = None,
    generic_name: Optional[str] = None,
    keywords: Any = None,
) -> str:
    """Render a FreeDesktop ``.desktop`` file body."""
    if isinstance(categories, (list, tuple)):
        cat_str = ";".join(str(c) for c in categories if c).rstrip(";") + ";"
    else:
        cat_str = str(categories or "Utility;")
        if not cat_str.endswith(";"):
            cat_str += ";"

    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={display_name}",
        f"Exec={exec_command}",
    ]
    if working_dir:
        lines.append(f"Path={working_dir}")
    lines.extend(
        [
            f"Icon={icon_name}",
            f"Comment={comment}",
            f"Categories={cat_str}",
            f"Terminal={str(bool(terminal)).lower()}",
        ]
    )
    if version:
        lines.append(f"Version={version}")
    if generic_name:
        lines.append(f"GenericName={generic_name}")
    if keywords:
        joined = ";".join(keywords) if isinstance(keywords, list) else str(keywords)
        lines.append(f"Keywords={joined.rstrip(';')};")

    return "\n".join(lines) + "\n"
