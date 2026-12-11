#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Pure .spec file rendering for PyInstaller (Analysis, EXE, COLLECT, macOS BUNDLE)."""

import glob
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from unifypy.core.config import extract_platform_section
from unifypy.core.macos_permissions import CONFIG_TO_PLIST_MAPPING
from unifypy.utils.paths import split_source_dest


def extract_macos_section(build_config: Dict[str, Any]) -> Dict[str, Any]:
    """Extract per-OS macOS config using the canonical layered precedence."""
    return extract_platform_section(build_config, "macos")


def _as_str_list(value: Any) -> List[str]:
    """Normalize schema ``stringOrArray`` values into a clean list of non-empty strings."""
    if isinstance(value, str):
        stripped = value.strip()
        return [stripped] if stripped else []
    if isinstance(value, (list, tuple)):
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return []


def to_spec_relative_path(path_value: Any, project_dir: Optional[Path]) -> Any:
    """Convert in-project paths to POSIX paths relative to *project_dir* for portable .spec files."""
    if not isinstance(path_value, str) or not path_value.strip() or project_dir is None:
        return path_value
    try:
        base_dir = project_dir.resolve()
        raw_path = Path(path_value)
        resolved = raw_path.resolve() if raw_path.is_absolute() else (base_dir / raw_path).resolve()
        return resolved.relative_to(base_dir).as_posix()
    except (ValueError, OSError):
        return path_value


def _normalize_path_list(items: Any, project_dir: Optional[Path]) -> List[Any]:
    return [to_spec_relative_path(item, project_dir) for item in _as_str_list(items)]


def _source_exists(source_path: str, project_dir: Optional[Path]) -> bool:
    if glob.has_magic(source_path):
        if glob.glob(source_path):
            return True
        if project_dir is not None and not os.path.isabs(source_path):
            return bool(glob.glob(str(project_dir / source_path)))
        return False
    if os.path.exists(source_path):
        return True
    if project_dir is not None:
        return (project_dir / source_path).exists()
    return False


def resolve_mapping_tuples(
    items: Any,
    *,
    current_platform: str,
    project_dir: Optional[Path] = None,
    on_warning: Optional[Callable[[str], None]] = None,
) -> List[Tuple[str, str]]:
    """Convert ``source:dest`` / ``source;dest`` strings (or a single string) into ``(source, dest)`` tuples."""
    tuples_list: List[Tuple[str, str]] = []
    for raw_item in _as_str_list(items):
        source_path, dest_path, _ = split_source_dest(
            raw_item, platform=current_platform
        )
        if dest_path is not None:
            resolved_dest = dest_path
        elif glob.has_magic(source_path):
            resolved_dest = "."
        else:
            resolved_dest = os.path.basename(source_path)
        if _source_exists(source_path, project_dir):
            spec_source = to_spec_relative_path(source_path, project_dir)
            tuples_list.append((spec_source, resolved_dest))
        elif on_warning:
            on_warning(f"跳过不存在的资源路径: {source_path}")
    return tuples_list


def _render_hook_collection_preamble(
    spec_config: Dict[str, Any],
    binaries: List[Tuple[str, str]],
    datas: List[Tuple[str, str]],
    hiddenimports: List[str],
) -> Optional[str]:
    collect_submods = _as_str_list(spec_config.get("collect_submodules"))
    collect_datas = _as_str_list(spec_config.get("collect_data"))
    collect_bins = _as_str_list(spec_config.get("collect_binaries"))
    collect_alls = _as_str_list(spec_config.get("collect_all"))
    copy_metas = _as_str_list(spec_config.get("copy_metadata"))
    rec_copy_metas = _as_str_list(spec_config.get("recursive_copy_metadata"))

    if not any(
        (
            collect_submods,
            collect_datas,
            collect_bins,
            collect_alls,
            copy_metas,
            rec_copy_metas,
        )
    ):
        return None

    imports: List[str] = []
    if collect_submods:
        imports.append("collect_submodules")
    if collect_datas:
        imports.append("collect_data_files")
    if collect_bins:
        imports.append("collect_dynamic_libs")
    if collect_alls:
        imports.append("collect_all")
    if copy_metas or rec_copy_metas:
        imports.append("copy_metadata")

    lines = [
        f"from PyInstaller.utils.hooks import {', '.join(imports)}",
        "",
        f"_unifypy_binaries = {binaries!r}",
        f"_unifypy_datas = {datas!r}",
        f"_unifypy_hiddenimports = {hiddenimports!r}",
    ]
    if collect_submods:
        lines.extend(
            [
                f"for _pkg in {collect_submods!r}:",
                "    _unifypy_hiddenimports += collect_submodules(_pkg)",
            ]
        )
    if collect_datas:
        lines.extend(
            [
                f"for _pkg in {collect_datas!r}:",
                "    _unifypy_datas += collect_data_files(_pkg)",
            ]
        )
    if collect_bins:
        lines.extend(
            [
                f"for _pkg in {collect_bins!r}:",
                "    _unifypy_binaries += collect_dynamic_libs(_pkg)",
            ]
        )
    if collect_alls:
        lines.extend(
            [
                f"for _pkg in {collect_alls!r}:",
                "    _d, _b, _h = collect_all(_pkg)",
                "    _unifypy_datas += _d",
                "    _unifypy_binaries += _b",
                "    _unifypy_hiddenimports += _h",
            ]
        )
    if copy_metas:
        lines.extend(
            [
                f"for _pkg in {copy_metas!r}:",
                "    _unifypy_datas += copy_metadata(_pkg)",
            ]
        )
    if rec_copy_metas:
        lines.extend(
            [
                f"for _pkg in {rec_copy_metas!r}:",
                "    _unifypy_datas += copy_metadata(_pkg, recursive=True)",
            ]
        )
    return "\n".join(lines)


def _render_analysis_block(
    spec_config: Dict[str, Any],
    entry_script: str,
    *,
    current_platform: str,
    project_dir: Optional[Path],
    on_warning: Optional[Callable[[str], None]],
) -> str:
    binaries = resolve_mapping_tuples(
        spec_config.get("add_binary", []),
        current_platform=current_platform,
        project_dir=project_dir,
        on_warning=on_warning,
    )
    datas = resolve_mapping_tuples(
        spec_config.get("add_data", []),
        current_platform=current_platform,
        project_dir=project_dir,
        on_warning=on_warning,
    )
    hiddenimports = _as_str_list(spec_config.get("hidden_import"))
    excludes = _as_str_list(spec_config.get("exclude_module"))
    spec_entry = to_spec_relative_path(entry_script, project_dir)
    pathex = _normalize_path_list(spec_config.get("pathex"), project_dir)

    raw_hook_dirs = _as_str_list(spec_config.get("additional_hooks_dir"))
    for extra_hook in _as_str_list(spec_config.get("hooks")):
        if extra_hook not in raw_hook_dirs:
            raw_hook_dirs.append(extra_hook)
    hookspath = _normalize_path_list(raw_hook_dirs, project_dir)
    runtime_hooks = _normalize_path_list(spec_config.get("runtime_hook"), project_dir)

    preamble = _render_hook_collection_preamble(
        spec_config, binaries, datas, hiddenimports
    )
    binaries_expr = "_unifypy_binaries" if preamble else repr(binaries)
    datas_expr = "_unifypy_datas" if preamble else repr(datas)
    hidden_expr = "_unifypy_hiddenimports" if preamble else repr(hiddenimports)

    analysis_lines = [
        "a = Analysis(",
        f"    [{spec_entry!r}],",
        f"    pathex={pathex!r},",
        f"    binaries={binaries_expr},",
        f"    datas={datas_expr},",
        f"    hiddenimports={hidden_expr},",
        f"    hookspath={hookspath!r},",
        "    hooksconfig={},",
        f"    runtime_hooks={runtime_hooks!r},",
        f"    excludes={excludes!r},",
        "    win_no_prefer_redirects=False,",
        "    win_private_assemblies=False,",
        "    cipher=block_cipher,",
        f"    noarchive={bool(spec_config.get('noarchive', False))},",
    ]
    raw_optimize = spec_config.get("optimize")
    if raw_optimize is not None and str(raw_optimize).strip() != "":
        try:
            opt_level = int(raw_optimize)
            analysis_lines.append(f"    optimize={opt_level},")
        except (TypeError, ValueError):
            if on_warning:
                on_warning(f"忽略无效的 optimize 配置值: {raw_optimize!r}")
    analysis_lines.append(")")
    analysis_text = "\n".join(analysis_lines)
    if preamble:
        return f"{preamble}\n\n{analysis_text}"
    return analysis_text


def _render_exe_block(
    spec_config: Dict[str, Any],
    app_name: str,
    project_dir: Optional[Path] = None,
) -> str:
    is_onefile = bool(spec_config.get("onefile", False))
    if "windowed" in spec_config and spec_config["windowed"] is not None:
        console = not bool(spec_config["windowed"])
    elif "console" in spec_config and spec_config["console"] is not None:
        console = bool(spec_config["console"])
    else:
        console = True
    upx_enabled = not bool(spec_config.get("noupx", False))

    lines = ["exe = EXE(", "    pyz,", "    a.scripts,"]
    if is_onefile:
        lines.extend(["    a.binaries,", "    a.zipfiles,", "    a.datas,"])
    else:
        lines.extend(["    [],", "    exclude_binaries=True,"])

    lines.extend(
        [
            f"    name={app_name!r},",
            f"    debug={bool(spec_config.get('debug', False))},",
            "    bootloader_ignore_signals=False,",
            f"    strip={bool(spec_config.get('strip', False))},",
            f"    upx={upx_enabled},",
            f"    upx_exclude={spec_config.get('upx_exclude', [])!r},",
            "    runtime_tmpdir=None,",
            f"    console={console},",
            "    disable_windowed_traceback=False,",
        ]
    )

    optional_kwargs = [
        (
            "contents_directory",
            spec_config.get("contents_directory") if not is_onefile else None,
        ),
        ("target_arch", spec_config.get("target_architecture")),
        ("codesign_identity", spec_config.get("codesign_identity")),
        (
            "entitlements_file",
            to_spec_relative_path(spec_config.get("osx_entitlements_file"), project_dir),
        ),
        ("icon", to_spec_relative_path(spec_config.get("icon"), project_dir)),
        (
            "version",
            to_spec_relative_path(spec_config.get("version_file"), project_dir),
        ),
    ]
    for param_name, param_value in optional_kwargs:
        if param_value is not None and param_value != "":
            lines.append(f"    {param_name}={param_value!r},")

    for bool_flag in ("uac_admin", "uac_uiaccess"):
        if spec_config.get(bool_flag):
            lines.append(f"    {bool_flag}=True,")

    lines.append(")")
    return "\n".join(lines)


def _render_collect_block(spec_config: Dict[str, Any], app_name: str) -> str:
    upx_enabled = not bool(spec_config.get("noupx", False))
    return (
        "\ncoll = COLLECT(\n"
        "    exe,\n"
        "    a.binaries,\n"
        "    a.zipfiles,\n"
        "    a.datas,\n"
        f"    strip={bool(spec_config.get('strip', False))},\n"
        f"    upx={upx_enabled},\n"
        f"    upx_exclude={spec_config.get('upx_exclude', [])!r},\n"
        f"    name={app_name!r},\n"
        ")"
    )


def _render_macos_bundle_block(
    spec_config: Dict[str, Any],
    app_name: str,
    project_dir: Optional[Path] = None,
) -> str:
    macos_config = extract_macos_section(spec_config)
    bundle_id = (
        macos_config.get("bundle_identifier")
        or spec_config.get("osx_bundle_identifier")
        or f"com.example.{app_name.lower()}"
    )
    display_name = spec_config.get("display_name") or app_name
    version = spec_config.get("version", "1.0.0")
    publisher = spec_config.get("publisher", "Unknown")

    info_plist: Dict[str, Any] = {
        "CFBundleName": app_name,
        "CFBundleDisplayName": display_name,
        "CFBundleExecutable": app_name,
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": version,
        "CFBundleShortVersionString": version,
        "CFBundleIdentifier": bundle_id,
        "NSPrincipalClass": "NSApplication",
        "CFBundleDevelopmentRegion": "en",
        "LSHasLocalizedDisplayName": True,
        "NSHighResolutionCapable": macos_config.get("high_resolution_capable", True),
        "LSMinimumSystemVersion": macos_config.get(
            "minimum_system_version", "10.13.0"
        ),
        "LSApplicationCategoryType": macos_config.get(
            "category", "public.app-category.productivity"
        ),
        "NSHumanReadableCopyright": macos_config.get(
            "copyright", f"Copyright © 2024 {publisher}"
        ),
        "LSUIElement": macos_config.get("ui_element", False),
        "NSSupportsAutomaticGraphicsSwitching": macos_config.get(
            "supports_automatic_graphics_switching", True
        ),
    }

    for config_key, plist_key in CONFIG_TO_PLIST_MAPPING.items():
        if config_key in macos_config:
            info_plist[plist_key] = macos_config[config_key]

    if "app_transport_security" in macos_config:
        info_plist["NSAppTransportSecurity"] = macos_config["app_transport_security"]

    bundle_icon = to_spec_relative_path(spec_config.get("icon"), project_dir)
    return (
        "\napp = BUNDLE(\n"
        "    coll,\n"
        f"    name={f'{app_name}.app'!r},\n"
        f"    icon={bundle_icon!r},\n"
        f"    bundle_identifier={bundle_id!r},\n"
        f"    info_plist={info_plist!r},\n"
        ")"
    )


def render_spec_file(
    spec_config: Dict[str, Any],
    entry_script: str,
    *,
    current_platform: str,
    project_dir: Optional[Path] = None,
    on_warning: Optional[Callable[[str], None]] = None,
) -> str:
    """Render complete PyInstaller ``.spec`` file source text."""
    app_name = spec_config.get("name") or Path(entry_script).stem
    analysis_block = _render_analysis_block(
        spec_config,
        entry_script,
        current_platform=current_platform,
        project_dir=project_dir,
        on_warning=on_warning,
    )
    exe_block = _render_exe_block(spec_config, app_name, project_dir=project_dir)

    collect_block = ""
    bundle_block = ""
    if not spec_config.get("onefile", False):
        collect_block = _render_collect_block(spec_config, app_name)
        if current_platform == "macos":
            bundle_block = _render_macos_bundle_block(
                spec_config, app_name, project_dir=project_dir
            )

    return (
        "# -*- mode: python ; coding: utf-8 -*-\n"
        "# Generated by UnifyPy 2.0\n\n"
        "block_cipher = None\n\n"
        f"{analysis_block}\n\n"
        "pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)\n\n"
        f"{exe_block}"
        f"{collect_block}"
        f"{bundle_block}\n"
    )
