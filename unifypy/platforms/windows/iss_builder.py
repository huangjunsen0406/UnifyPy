#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Inno Setup (.iss) template rendering."""

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

from unifypy.utils.paths import TEMPLATES_DIR

_DEFAULT_ISS_TEMPLATE = TEMPLATES_DIR / "setup.iss.template"


def _resolve_app_id(raw_app_id: Optional[str], app_name: str) -> str:
    if raw_app_id:
        return raw_app_id.strip("{}")
    name_hash = hashlib.md5(app_name.encode("utf-8")).hexdigest()[:8].upper()
    return f"C4D8B3F2-1234-5678-9ABC-{name_hash}12345678"


def _build_source_entry(source_path: Path, app_name: str) -> tuple:
    win_source = str(source_path).replace("/", "\\")
    if source_path.is_file():
        entry = f'Source: "{win_source}"; DestDir: "{{app}}"; Flags: ignoreversion'
        return entry, source_path.name

    entry = (
        f'Source: "{win_source}\\*"; DestDir: "{{app}}"; '
        "Flags: ignoreversion recursesubdirs createallsubdirs"
    )
    return entry, f"{app_name}.exe"


def _apply_conditional_blocks(template_text: str, conditions: Dict[str, bool]) -> str:
    rendered = template_text
    for open_tag, include_block in conditions.items():
        close_tag = open_tag.replace("#", "/")
        start_idx = rendered.find(open_tag)
        while start_idx != -1:
            end_idx = rendered.find(close_tag, start_idx)
            if end_idx == -1:
                break
            inner = rendered[start_idx + len(open_tag) : end_idx]
            replacement = inner if include_block else ""
            rendered = rendered[:start_idx] + replacement + rendered[end_idx + len(close_tag) :]
            start_idx = rendered.find(open_tag, start_idx + len(replacement))
    return rendered


def _resolve_inherited_file(
    explicit_key: str,
    format_config: Dict[str, Any],
    fallback_value: Optional[str],
    *,
    required_suffix: Optional[str] = None,
) -> str:
    """Return *format_config[explicit_key]* when explicitly provided, else *fallback_value* if it is a file."""
    if explicit_key in format_config and format_config[explicit_key] is not None:
        return str(format_config[explicit_key])
    if not fallback_value or not isinstance(fallback_value, str):
        return ""
    if required_suffix and not fallback_value.lower().endswith(required_suffix):
        return ""
    return fallback_value if os.path.isfile(fallback_value) else ""


def process_iss_template(
    template_path: Path,
    app_config: Dict[str, Any],
    format_config: Dict[str, Any],
    source_path: Path,
    output_path: Path,
    chinese_isl_path: Optional[str] = None,
) -> str:
    """Render an Inno Setup ``.iss`` script from *template_path*."""
    app_name = format_config.get("app_name") or app_config.get("name", "MyApp")
    app_version = format_config.get("app_version") or app_config.get("version", "1.0.0")
    publisher = (
        format_config.get("app_publisher")
        or format_config.get("publisher")
        or app_config.get("publisher", "Unknown Publisher")
    )
    display_name = (
        format_config.get("display_name")
        or app_config.get("display_name")
        or app_name
    )
    app_url = (
        str(format_config["app_url"])
        if "app_url" in format_config and format_config["app_url"] is not None
        else str(app_config.get("url") or app_config.get("homepage") or "")
    )
    app_id = _resolve_app_id(format_config.get("app_id"), app_name)

    source_files, exe_name = _build_source_entry(source_path, app_name)
    languages = format_config.get("languages") or []
    license_file = _resolve_inherited_file(
        "license_file", format_config, app_config.get("license")
    )
    setup_icon = _resolve_inherited_file(
        "setup_icon", format_config, app_config.get("icon"), required_suffix=".ico"
    )

    conditions = {
        "{{#APP_URL}}": bool(app_url),
        "{{#LICENSE_FILE}}": bool(license_file and os.path.exists(license_file)),
        "{{#SETUP_ICON}}": bool(setup_icon and os.path.exists(setup_icon)),
        "{{#CREATE_DESKTOP_ICON}}": bool(format_config.get("create_desktop_icon", True)),
        "{{#CREATE_START_MENU_ICON}}": bool(
            format_config.get("create_start_menu_icon", False)
        ),
        "{{#RUN_AFTER_INSTALL}}": bool(format_config.get("run_after_install", False)),
        "{{#CHINESE_SUPPORT}}": any(
            lang in ("chinesesimplified", "chinese") for lang in languages
        ),
    }

    rendered = _apply_conditional_blocks(
        template_path.read_text(encoding="utf-8"), conditions
    )

    replacements = {
        "{{APP_ID}}": app_id,
        "{{APP_NAME}}": app_name,
        "{{APP_VERSION}}": app_version,
        "{{APP_DISPLAY_NAME}}": display_name,
        "{{APP_PUBLISHER}}": publisher,
        "{{APP_URL}}": app_url,
        "{{OUTPUT_DIR}}": str(output_path.parent).replace("/", "\\"),
        "{{OUTPUT_FILENAME}}": output_path.stem,
        "{{SOURCE_FILES}}": source_files,
        "{{EXE_NAME}}": exe_name,
        "{{LICENSE_FILE}}": (
            str(Path(license_file).resolve()).replace("/", "\\")
            if conditions["{{#LICENSE_FILE}}"]
            else ""
        ),
        "{{SETUP_ICON}}": (
            str(Path(setup_icon).resolve()).replace("/", "\\")
            if conditions["{{#SETUP_ICON}}"]
            else ""
        ),
        "{{CHINESE_ISL_PATH}}": (
            chinese_isl_path or r"compiler:Languages\ChineseSimplified.isl"
        ),
    }

    for placeholder, value in replacements.items():
        rendered = rendered.replace(placeholder, value)

    rendered = re.sub(r"\{\{[#/][^}]+\}\}", "", rendered)
    rendered = re.sub(r"\n\s*\n\s*\n", "\n\n", rendered)
    return rendered.strip()


def generate_iss_script(
    app_config: Dict[str, Any],
    format_config: Dict[str, Any],
    source_path: Path,
    output_path: Path,
    project_chinese_file: Optional[str] = None,
) -> str:
    """Render an Inno Setup script using the bundled ``setup.iss.template``."""
    isl_path = (
        str(Path(project_chinese_file).resolve()).replace("/", "\\")
        if project_chinese_file
        else r"compiler:Languages\ChineseSimplified.isl"
    )
    return process_iss_template(
        template_path=_DEFAULT_ISS_TEMPLATE,
        app_config=app_config,
        format_config=format_config,
        source_path=source_path,
        output_path=output_path,
        chinese_isl_path=isl_path,
    )
