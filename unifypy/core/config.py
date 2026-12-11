#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Configuration loading, layered merging, JSON Schema validation, and path resolution."""

import copy
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from unifypy.utils.paths import SCHEMAS_DIR, resolve_against_project, split_source_dest

from . import logutil
from .platforms import normalize_platform

# Canonical OS section names allowed either at root or under ``platforms``.
_OS_SECTION_KEYS = ("windows", "macos", "linux")

# Container keys holding per-OS configuration blocks.
_PLATFORM_CONTAINER_KEYS = ("platforms", "platform_specific", *_OS_SECTION_KEYS)

# Single-file path fields resolved relative to project_dir before installer packaging.
_SINGLE_PATH_FIELDS = (
    "icon",
    "license",
    "readme",
    "entry",
    "setup_icon",
    "license_file",
    "readme_file",
    "volicon",
    "background",
    "eula",
    "version_file",
    "manifest",
)

# Array mapping fields (e.g. ["assets:assets"]) resolved relative to project_dir.
_ARRAY_PATH_FIELDS = ("add_data", "add_binary", "datas", "binaries")

# CLI arguments mapped directly onto top-level merged_config keys.
_DIRECT_CLI_KEYS = (
    "name",
    "display_name",
    "entry",
    "version",
    "publisher",
    "icon",
    "license",
    "readme",
    "hooks",
    "onefile",
    "windowed",
    "console",
    "skip_installer",
    "skip_exe",
    "inno_setup_path",
)

# Top-level/CLI keys forwarded into PyInstaller configuration.
_PYINSTALLER_FORWARD_KEYS = (
    "onefile",
    "windowed",
    "console",
    "icon",
    "name",
    "hooks",
    "distpath",
    "workpath",
    "specpath",
    "debug",
    "clean",
    "noconfirm",
    "strip",
    "noupx",
    "optimize",
)

# PyInstaller fields declared as stringOrArray in build.schema.json.
_PYINSTALLER_LIST_KEYS = (
    "add_data",
    "add_binary",
    "hidden_import",
    "exclude_module",
    "additional_hooks_dir",
    "runtime_hook",
    "collect_submodules",
    "collect_data",
    "collect_binaries",
    "collect_all",
    "copy_metadata",
    "recursive_copy_metadata",
    "pathex",
    "upx_exclude",
)


def _merge_dicts(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge *override* onto *base* (explicit override wins for scalars/lists)."""
    merged = base.copy()
    for key, value in override.items():
        if isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = _merge_dicts(merged[key], value)
        else:
            merged[key] = value
    return merged


def extract_platform_section(
    config_dict: Optional[Dict[str, Any]], platform: str
) -> Dict[str, Any]:
    """Extract per-OS config from legacy ``platform_specific``, ``platforms.<os>``, or root ``<os>``."""
    if not isinstance(config_dict, dict) or not platform:
        return {}

    combined: Dict[str, Any] = {}
    legacy = config_dict.get("platform_specific")
    if isinstance(legacy, dict) and isinstance(legacy.get(platform), dict):
        combined = _merge_dicts(combined, legacy[platform])

    platforms = config_dict.get("platforms")
    if isinstance(platforms, dict) and isinstance(platforms.get(platform), dict):
        combined = _merge_dicts(combined, platforms[platform])

    direct = config_dict.get(platform)
    if isinstance(direct, dict):
        combined = _merge_dicts(combined, direct)

    return combined


class ConfigManager:
    """Load, merge, validate, and resolve paths for UnifyPy build configurations.

    Merge precedence (lowest to highest):
        defaults < top-level shared keys < active OS section overrides < format options < CLI args
    """

    # Installer-specific sub-dicts kept inside ``platforms.<os>`` rather than hoisted.
    INSTALLER_KEYS: Set[str] = {
        "deb",
        "rpm",
        "appimage",
        "inno_setup",
        "msi",
        "dmg",
        "create_dmg",
        "notarize",
        "formats",
        "zip",
        "exe",
    }

    # Shared keys intentionally overridable per OS without triggering duplicate-key warnings.
    EXPECTED_OVERRIDE_KEYS: Set[str] = {
        "pyinstaller",
        "icon",
        "name",
        "version",
        "display_name",
        "description",
        "entry",
        "publisher",
        "license",
        "readme",
        "url",
        "homepage",
        "hooks",
    }

    def __init__(
        self,
        config_path: Optional[str] = None,
        args: Optional[Dict[str, Any]] = None,
    ):
        self.args: Dict[str, Any] = args or {}
        self.raw_config: Dict[str, Any] = {}
        self.current_platform: str = normalize_platform()

        raw_project_dir = self.args.get("project_dir")
        self.project_dir: Path = (
            Path(raw_project_dir).resolve() if raw_project_dir else Path.cwd()
        )

        self.config_path: Optional[str] = None
        if config_path:
            resolved_cfg = resolve_against_project(config_path, self.project_dir).resolve()
            self.config_path = str(resolved_cfg)
            self.raw_config = self._load_json_config(self.config_path)

        self.merged_config: Dict[str, Any] = self._merge_all_configs()
        self._validate_schema()
        self._validate_config()

    def _validate_schema(self) -> None:
        """Validate ``raw_config`` against ``build.schema.json`` when ``jsonschema`` is installed."""
        if not self.raw_config:
            return
        try:
            from jsonschema import Draft7Validator
        except ImportError:
            logutil.warn_once_schema_missing()
            return

        schema_path = SCHEMAS_DIR / "build.schema.json"
        if not schema_path.exists():
            return

        try:
            with open(schema_path, "r", encoding="utf-8") as handle:
                schema = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logutil.warn(f"无法加载 JSON Schema: {exc}")
            return

        validator = Draft7Validator(schema)
        errors = sorted(
            validator.iter_errors(self.raw_config), key=lambda err: list(err.path)
        )
        if not errors:
            return

        details = [
            f"{'.'.join(str(p) for p in err.absolute_path) or '(root)'}: {err.message}"
            for err in errors
        ]
        raise ValueError("配置 JSON Schema 校验失败: " + "; ".join(details))

    def resolve_path(self, path_value: str) -> Path:
        """Resolve *path_value* relative to ``self.project_dir``."""
        return resolve_against_project(path_value, self.project_dir)

    def preprocess_paths(self, build_config: Dict[str, Any]) -> Dict[str, Any]:
        """Return a deep copy of *build_config* with relative file paths resolved to ``project_dir``."""
        resolved = copy.deepcopy(build_config)
        self._resolve_dict_paths(resolved, recurse=False)

        for section_key in ("windows", "macos", "linux", "platforms", "pyinstaller"):
            section = resolved.get(section_key)
            if isinstance(section, dict):
                self._resolve_dict_paths(section, recurse=True)

        return resolved

    def _resolve_dict_paths(self, section: Dict[str, Any], *, recurse: bool) -> None:
        for field in _SINGLE_PATH_FIELDS:
            raw_val = section.get(field)
            if isinstance(raw_val, str) and raw_val and not os.path.isabs(raw_val):
                if (
                    field == "license"
                    and self._looks_like_spdx_identifier(raw_val)
                    and not (self.project_dir / raw_val).exists()
                ):
                    continue
                section[field] = str(self.project_dir / raw_val)

        for array_field in _ARRAY_PATH_FIELDS:
            items = section.get(array_field)
            if isinstance(items, list) and items:
                section[array_field] = [
                    self._resolve_mapping_item(item) if isinstance(item, str) else item
                    for item in items
                ]

        if recurse:
            for child in section.values():
                if isinstance(child, dict):
                    self._resolve_dict_paths(child, recurse=True)

    def _resolve_mapping_item(self, item: str) -> str:
        source, dest, separator = split_source_dest(item, platform=self.current_platform)
        resolved_source = (
            str(self.project_dir / source) if not os.path.isabs(source) else source
        )
        if dest is not None and separator is not None:
            return f"{resolved_source}{separator}{dest}"
        return resolved_source

    @staticmethod
    def _load_json_config(config_path: str) -> Dict[str, Any]:
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        try:
            with open(config_path, "r", encoding="utf-8-sig") as handle:
                return json.load(handle)
        except json.JSONDecodeError as exc:
            raise json.JSONDecodeError(f"配置文件格式错误: {exc}", exc.doc, exc.pos)
        except OSError as exc:
            raise OSError(f"读取配置文件失败: {exc}") from exc

    def _deep_merge(
        self, base: Dict[str, Any], override: Dict[str, Any]
    ) -> Dict[str, Any]:
        return _merge_dicts(base, override)

    def _merge_all_configs(self) -> Dict[str, Any]:
        merged = self._default_config()

        if self.raw_config:
            global_section = {
                k: v
                for k, v in self.raw_config.items()
                if k not in _PLATFORM_CONTAINER_KEYS
            }
            merged = self._deep_merge(merged, global_section)

            normalized_platforms: Dict[str, Any] = {}
            raw_platforms = self.raw_config.get("platforms")
            if isinstance(raw_platforms, dict):
                normalized_platforms = copy.deepcopy(raw_platforms)

            for os_key in _OS_SECTION_KEYS:
                os_cfg = extract_platform_section(self.raw_config, os_key)
                if os_cfg:
                    normalized_platforms[os_key] = os_cfg

            if normalized_platforms:
                merged["platforms"] = normalized_platforms
            if "platform_specific" in self.raw_config:
                merged["platform_specific"] = self.raw_config["platform_specific"]

        platform_section = self.get_platform_config()
        if platform_section:
            general_overrides = {
                k: v for k, v in platform_section.items() if k not in self.INSTALLER_KEYS
            }
            if general_overrides:
                merged = self._deep_merge(merged, general_overrides)

        if self.args:
            cli_overrides = {
                key: self.args[key]
                for key in _DIRECT_CLI_KEYS
                if key in self.args and self.args[key] is not None
            }
            merged = self._deep_merge(merged, cli_overrides)

        return merged

    @staticmethod
    def _default_config() -> Dict[str, Any]:
        return {
            "name": "UnknownApp",
            "version": "1.0.0",
            "entry": "main.py",
            "publisher": "Unknown Publisher",
            "onefile": False,
            "skip_installer": False,
            "pyinstaller": {"clean": True, "noconfirm": True},
        }

    def get_platform_config(self, platform: Optional[str] = None) -> Dict[str, Any]:
        """Return per-OS configuration dict from root ``<os>`` or ``platforms.<os>``."""
        if not self.raw_config:
            return {}
        target_platform = platform or self.current_platform
        return extract_platform_section(self.raw_config, target_platform)

    # Backward-compatible internal alias
    _get_platform_config = get_platform_config

    def _validate_config(self) -> None:
        errors: List[str] = []
        warnings: List[str] = []

        for required in ("name", "entry"):
            if not self.merged_config.get(required):
                errors.append(f"缺少必需配置项: {required}")

        entry_file = self.merged_config.get("entry")
        if entry_file and not self.resolve_path(entry_file).exists():
            errors.append(f"入口文件不存在: {entry_file}")

        for optional_file in ("icon", "license", "readme"):
            raw_path = self.merged_config.get(optional_file)
            if not raw_path:
                continue
            # Top-level ``license`` may also be an SPDX identifier like "MIT" rather than a file path.
            if optional_file == "license" and self._looks_like_spdx_identifier(raw_path):
                continue
            if not self.resolve_path(raw_path).exists():
                label = "图标" if optional_file == "icon" else optional_file
                warnings.append(f"{label}文件不存在: {raw_path}")

        for dup_key in self._find_unexpected_duplicate_keys():
            warnings.append(f"配置重复: {dup_key}")

        if errors:
            raise ValueError(f"配置验证失败: {'; '.join(errors)}")

        for warning in warnings:
            logutil.warn(warning)

    @staticmethod
    def _looks_like_spdx_identifier(value: Any) -> bool:
        if not isinstance(value, str):
            return False
        stripped = value.strip()
        if not stripped or "/" in stripped or "\\" in stripped:
            return False
        lower = stripped.lower()
        if lower in ("license", "copying", "notice") or "." in lower:
            return False
        return len(stripped) <= 32

    def _find_unexpected_duplicate_keys(self) -> List[str]:
        if not self.raw_config:
            return []
        global_keys = set(self.raw_config.keys()) - set(_PLATFORM_CONTAINER_KEYS)
        platform_keys = set(self.get_platform_config().keys())
        return sorted((global_keys & platform_keys) - self.EXPECTED_OVERRIDE_KEYS)

    def get(self, dotted_key: str, default: Any = None) -> Any:
        current: Any = self.merged_config
        for segment in dotted_key.split("."):
            if not isinstance(current, dict) or segment not in current:
                return default
            current = current[segment]
        return current

    def get_pyinstaller_config(self) -> Dict[str, Any]:
        """Build effective PyInstaller options (top-level < pyinstaller section < CLI)."""
        py_config: Dict[str, Any] = {
            key: self.merged_config[key]
            for key in _PYINSTALLER_FORWARD_KEYS
            if self.merged_config.get(key) is not None
        }

        py_section = self.merged_config.get("pyinstaller")
        if isinstance(py_section, dict):
            py_config = self._deep_merge(py_config, py_section)

        for key in _PYINSTALLER_FORWARD_KEYS:
            if key in self.args and self.args[key] is not None:
                py_config[key] = self.args[key]

        # Ensure CLI --console / --windowed mutually override any file-level setting.
        if self.args.get("console") is True:
            py_config["windowed"] = False
            py_config["console"] = True
        elif self.args.get("windowed") is True:
            py_config["windowed"] = True
            py_config["console"] = False

        if self.current_platform == "macos":
            bundle_id = self.get_platform_config("macos").get("bundle_identifier")
            if bundle_id:
                py_config["osx_bundle_identifier"] = bundle_id

        for list_key in _PYINSTALLER_LIST_KEYS:
            val = py_config.get(list_key)
            if isinstance(val, str):
                cleaned = val.strip()
                py_config[list_key] = [cleaned] if cleaned else []

        return py_config

    def get_platform_installer_config(self, installer_type: str) -> Dict[str, Any]:
        value = self.get_platform_config().get(installer_type)
        return value if isinstance(value, dict) else {}

    def get_app_info(self) -> Dict[str, Any]:
        return {
            "name": self.get("name"),
            "display_name": self.get("display_name") or self.get("name"),
            "version": self.get("version"),
            "publisher": self.get("publisher"),
            "entry": self.get("entry"),
            "icon": self.get("icon"),
            "license": self.get("license"),
            "readme": self.get("readme"),
        }

    def save_merged_config(self, output_path: str) -> None:
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(self.merged_config, handle, indent=2, ensure_ascii=False)
