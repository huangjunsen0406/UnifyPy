#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""PyInstaller command builder, validation, entitlements setup, and .spec facade."""

import glob
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..core.config import extract_platform_section
from ..core.macos_permissions import CONFIG_TO_PLIST_MAPPING
from ..core.platforms import normalize_platform
from ..utils.entitlements_generator import EntitlementsGenerator
from ..utils.icon_converter import IconConverter
from ..utils.macos_codesign import resolve_codesign_identity
from ..utils.paths import resolve_against_project, split_source_dest
from .options import BOOLEAN_OPTIONS, LIST_OPTIONS, PYINSTALLER_OPTIONS
from .spec_renderer import render_spec_file

_BUNDLE_ID_RE = re.compile(
    r"^[a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?"
    r"(\.[a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?)*$"
)
_NUMERIC_VERSION_RE = re.compile(r"^\d+(\.\d+)*$")


class PyInstallerConfigBuilder:
    """Translate UnifyPy configuration into PyInstaller argv, .spec files, and entitlements."""

    # Re-export option tables for backward-compatible class attribute access.
    PYINSTALLER_OPTIONS = PYINSTALLER_OPTIONS
    BOOLEAN_OPTIONS = BOOLEAN_OPTIONS
    LIST_OPTIONS = LIST_OPTIONS

    def __init__(
        self,
        current_platform: Optional[str] = None,
        verbose: bool = False,
        progress_callback: Optional[Callable[[str, str], None]] = None,
        project_dir: Optional[Path] = None,
    ):
        self.current_platform: str = current_platform or normalize_platform()
        self.verbose: bool = verbose
        self.progress_callback = progress_callback
        self.project_dir: Optional[Path] = project_dir
        self.entitlements_generator = EntitlementsGenerator(
            progress_callback=progress_callback
        )
        self.icon_converter = IconConverter(
            verbose=verbose, progress_callback=progress_callback
        )

    def _log(self, message: str, level: str = "info") -> None:
        if self.progress_callback:
            self.progress_callback(message, level)
        elif self.verbose or level in ("warning", "error"):
            print(message)

    def build_command(self, py_config: Dict[str, Any], entry_script: str) -> List[str]:
        """Build direct ``pyinstaller`` CLI arguments from *py_config*."""
        command = ["pyinstaller"]
        for config_key, value in py_config.items():
            option_flag = self.PYINSTALLER_OPTIONS.get(config_key)
            if not option_flag:
                continue
            command.extend(self._expand_option_args(config_key, option_flag, value))
        command.append(entry_script)
        return command

    def _expand_option_args(
        self, config_key: str, option_flag: str, value: Any
    ) -> List[str]:
        if config_key in self.BOOLEAN_OPTIONS:
            return [option_flag] if value else []

        if config_key in self.LIST_OPTIONS:
            raw_items = value if isinstance(value, list) else ([value] if isinstance(value, str) else [])
            expanded: List[str] = []
            for raw_item in raw_items:
                normalized = self._normalize_list_item(config_key, raw_item)
                if normalized is not None:
                    expanded.extend([option_flag, normalized])
            return expanded

        if value is not None and str(value).strip():
            return [option_flag, str(value)]
        return []

    def _normalize_list_item(self, config_key: str, item: str) -> Optional[str]:
        if config_key not in ("add_data", "add_binary"):
            return item

        source, dest, _ = split_source_dest(item, platform=self.current_platform)
        if not self._source_path_exists(source):
            self._log(f"跳过不存在的资源路径: {source} (来自 {config_key})", "warning")
            return None

        if dest is None:
            return source
        target_sep = ";" if self.current_platform == "windows" else ":"
        return f"{source}{target_sep}{dest}"

    def _source_path_exists(self, source_path: str) -> bool:
        if glob.has_magic(source_path):
            if glob.glob(source_path):
                return True
            if self.project_dir is not None and not os.path.isabs(source_path):
                return bool(glob.glob(str(self.project_dir / source_path)))
            return False
        if os.path.exists(source_path):
            return True
        if self.project_dir is not None:
            return (self.project_dir / source_path).exists()
        return False

    def build_spec_file_content(
        self, spec_config: Dict[str, Any], entry_script: str
    ) -> str:
        """Render PyInstaller ``.spec`` file content from *spec_config*."""
        return render_spec_file(
            spec_config,
            entry_script,
            current_platform=self.current_platform,
            project_dir=self.project_dir,
            on_warning=lambda msg: self._log(msg, "warning"),
        )

    def validate_config(self, py_config: Dict[str, Any]) -> List[str]:
        """Validate PyInstaller options and return human-readable error strings."""
        errors: List[str] = []

        if py_config.get("onefile") and py_config.get("onedir"):
            errors.append("onefile 和 onedir 选项互斥")
        if py_config.get("windowed") and py_config.get("console"):
            errors.append("windowed 和 console 选项互斥")

        for file_opt in (
            "icon",
            "version_file",
            "manifest",
            "splash",
            "osx_entitlements_file",
        ):
            file_path = py_config.get(file_opt)
            if file_path and not self._source_path_exists(file_path):
                errors.append(f"{file_opt} 指定的文件不存在: {file_path}")

        for dir_opt in ("distpath", "workpath", "specpath", "upx_dir"):
            dir_path = py_config.get(dir_opt)
            if dir_path and not os.path.isdir(dir_path):
                errors.append(f"{dir_opt} 指定的目录不存在: {dir_path}")

        if self.current_platform == "macos":
            errors.extend(self._validate_macos_config(py_config))

        return errors

    def _validate_macos_config(self, build_config: Dict[str, Any]) -> List[str]:
        errors: List[str] = []
        macos_config = extract_platform_section(build_config, "macos")
        if not macos_config:
            return errors

        bundle_id = macos_config.get("bundle_identifier")
        if bundle_id and not _BUNDLE_ID_RE.match(bundle_id):
            errors.append(f"Bundle Identifier 格式无效: {bundle_id}")

        min_version = macos_config.get("minimum_system_version")
        if min_version and not _NUMERIC_VERSION_RE.match(min_version):
            errors.append(f"系统最低版本格式无效: {min_version}")

        for key in CONFIG_TO_PLIST_MAPPING:
            if key not in macos_config:
                continue
            description = str(macos_config[key] or "").strip()
            if not description:
                errors.append(f"macOS 权限描述不能为空: {key}")
            elif len(description) < 10:
                errors.append(f"macOS 权限描述过短，建议提供更详细的说明: {key}")

        ats_config = macos_config.get("app_transport_security")
        if isinstance(ats_config, dict) and ats_config.get("NSAllowsArbitraryLoads"):
            errors.append("建议不要开启 NSAllowsArbitraryLoads，这会降低应用安全性")

        return errors

    @staticmethod
    def _extract_explicit_entitlements(
        build_config: Dict[str, Any], macos_config: Dict[str, Any]
    ) -> Optional[str]:
        macos_py = macos_config.get("pyinstaller")
        merged_py = build_config.get("pyinstaller")
        candidates = (
            macos_py.get("osx_entitlements_file") if isinstance(macos_py, dict) else None,
            merged_py.get("osx_entitlements_file") if isinstance(merged_py, dict) else None,
            build_config.get("osx_entitlements_file"),
        )
        for candidate in candidates:
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
        return None

    def generate_entitlements_if_needed(
        self,
        build_config: Dict[str, Any],
        project_dir: Path,
        development: bool = False,
    ) -> Optional[str]:
        """Resolve or generate ``entitlements.plist`` for macOS builds.

        Precedence:
            1. Explicit ``osx_entitlements_file`` (resolved relative to *project_dir*).
               If the configured file is missing, warn and regenerate it at that path.
            2. User-managed ``<project_dir>/entitlements.plist`` if present.
            3. Auto-generated ``<project_dir>/build/entitlements.plist`` (always rebuilt
               fresh when entitlements are needed so mode/config changes never go stale).
        """
        if self.current_platform != "macos":
            return None

        project_root = Path(project_dir)
        macos_config = extract_platform_section(build_config, "macos")

        explicit_raw = self._extract_explicit_entitlements(build_config, macos_config)
        if explicit_raw:
            explicit_path = resolve_against_project(explicit_raw, project_root)
            if explicit_path.is_file():
                self.entitlements_generator.validate_entitlements_file(explicit_path)
                self._log(f"使用配置指定的 entitlements.plist: {explicit_path}", "info")
                return str(explicit_path)

            if explicit_path.exists():
                raise ValueError(
                    f"osx_entitlements_file 指向的路径不是文件: {explicit_path}"
                )

            self._log(
                f"配置指定的 entitlements.plist 不存在，将按当前配置重新生成: {explicit_path}",
                "warning",
            )
            if not self.entitlements_generator.generate_entitlements_file(
                macos_config, explicit_path, development
            ):
                raise RuntimeError(f"重新生成 entitlements.plist 失败: {explicit_path}")
            self._log(f"已重新生成 entitlements.plist: {explicit_path}", "success")
            return str(explicit_path)

        project_entitlements = project_root / "entitlements.plist"
        if project_entitlements.is_file():
            self.entitlements_generator.validate_entitlements_file(project_entitlements)
            self._log(f"复用项目现有 entitlements.plist: {project_entitlements}", "info")
            return str(project_entitlements)

        if not self._needs_entitlements(
            macos_config, build_config=build_config, development=development
        ):
            return None

        generated_path = project_root / "build" / "entitlements.plist"
        if not self.entitlements_generator.generate_entitlements_file(
            macos_config, generated_path, development
        ):
            raise RuntimeError(f"自动生成 entitlements.plist 失败: {generated_path}")

        self._log(f"已生成 entitlements.plist: {generated_path}", "success")
        summary = self.entitlements_generator.get_required_entitlements_summary(
            macos_config
        )
        for category, permissions in summary.items():
            self._log(f"权限需求 [{category}]: {', '.join(permissions)}", "info")

        return str(generated_path)

    @staticmethod
    def _needs_entitlements(
        macos_config: Dict[str, Any],
        build_config: Optional[Dict[str, Any]] = None,
        development: bool = False,
    ) -> bool:
        if development:
            return True
        if any(macos_config.get(key) for key in CONFIG_TO_PLIST_MAPPING):
            return True
        if any(
            macos_config.get(key)
            for key in (
                "sandboxed",
                "app_transport_security",
                "app_groups",
                "print_access",
                "allow_jit",
                "allow_unsigned_executable_memory",
                "allow_dyld_environment_variables",
            )
        ):
            return True
        if macos_config.get("disable_library_validation") is not None:
            return True
        if build_config is not None and resolve_codesign_identity(build_config):
            return True
        return False

    def update_config_with_auto_entitlements(
        self,
        build_config: Dict[str, Any],
        project_dir: Path,
        development: bool = False,
    ) -> Dict[str, Any]:
        updated = build_config.copy()
        entitlements_path = self.generate_entitlements_if_needed(
            build_config, project_dir, development
        )
        if entitlements_path:
            py_section = dict(updated.get("pyinstaller") or {})
            py_section["osx_entitlements_file"] = entitlements_path
            updated["pyinstaller"] = py_section
        return updated

    def convert_icon_for_platform(
        self, py_config: Dict[str, Any], project_dir: Path
    ) -> Dict[str, Any]:
        """Convert configured icon to host OS native format (.icns / .ico / .png)."""
        processed = py_config.copy()
        icon_path = py_config.get("icon")
        if not icon_path:
            return processed

        target_format = (
            "icns"
            if self.current_platform == "macos"
            else ("ico" if self.current_platform == "windows" else "png")
        )
        converted = self.icon_converter.ensure_icon_format(
            icon_path, target_format, project_dir
        )
        if converted:
            processed["icon"] = converted
            self._log(f"图标已转换为 {target_format.upper()}: {converted}", "info")
        else:
            self._log(f"图标转换失败，保留原始文件: {icon_path}", "warning")
        return processed

    # Backward-compatible internal alias
    _icon_platform = convert_icon_for_platform
