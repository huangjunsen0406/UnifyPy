#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS .app bundle post-processing: localization, Info.plist permissions, and signing."""

import locale
import os
import plistlib
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from unifypy.core import logutil
from unifypy.core.config import extract_platform_section
from unifypy.core.macos_permissions import CONFIG_TO_PLIST_MAPPING
from unifypy.core.platforms import normalize_platform
from unifypy.utils.macos_codesign import resolve_codesign_identity
from unifypy.utils.paths import resolve_against_project


def _extract_macos_config(config_manager) -> Dict[str, Any]:
    """Read macOS configuration from ``ConfigManager`` or raw build config dict."""
    if hasattr(config_manager, "get_platform_config"):
        section = config_manager.get_platform_config("macos")
        if isinstance(section, dict) and section:
            return section
    raw = getattr(config_manager, "raw_config", None) or {}
    return extract_platform_section(raw, "macos")


class MacOSPostProcessor:
    """Post-process PyInstaller ``.app`` bundles on macOS."""

    def __init__(
        self,
        info_plist_updater,
        macos_codesigner,
        pyinstaller_builder,
        verbose: bool = False,
    ):
        self.info_plist_updater = info_plist_updater
        self.macos_codesigner = macos_codesigner
        self.pyinstaller_builder = pyinstaller_builder
        self.verbose: bool = verbose
        self._active_config: Any = None

    @staticmethod
    def is_macos() -> bool:
        return normalize_platform() == "macos"

    def prepare_entitlements_config(
        self, config_manager, project_dir: Path, args: Any
    ) -> dict:
        if not self.is_macos():
            return {}

        # Default to production entitlements; opt into debug permissions only via --development/--debug.
        development = bool(
            getattr(args, "development", False) or getattr(args, "debug", False)
        )
        effective_config = (
            getattr(config_manager, "merged_config", None)
            or getattr(config_manager, "raw_config", None)
            or {}
        )
        return self.pyinstaller_builder.update_config_with_auto_entitlements(
            effective_config, project_dir, development
        )

    def process_built_app(
        self,
        app_name: str,
        dist_dir: Path,
        config_manager,
        project_dir: Path,
    ) -> bool:
        if not self.is_macos():
            return True

        app_path = dist_dir / f"{app_name}.app"
        if not app_path.exists():
            logutil.warn(f"未找到 macOS .app 包: {app_path}")
            return False

        display_name = config_manager.get("display_name")
        if display_name and display_name != app_name:
            self._write_localized_display_name(app_path, display_name)

        if not self._update_info_plist(app_path, config_manager):
            raise RuntimeError(f"更新 macOS Info.plist 失败: {app_path}")

        self._active_config = config_manager
        try:
            self._sign_app(app_path, project_dir)
            if not self._verify_code_signature(app_path):
                raise RuntimeError(f"macOS 代码签名校验未通过: {app_path}")
        finally:
            self._active_config = None

        if self.verbose:
            self._verify_info_plist(app_path, config_manager)

        # Launchpad displays the .app bundle's filename directly when localized strings are cached.
        if display_name and display_name != app_name:
            self._rename_app_bundle(app_path, dist_dir, display_name)

        return True

    def _rename_app_bundle(
        self, app_path: Path, dist_dir: Path, display_name: str
    ) -> Path:
        """Safely rename ``<app_name>.app`` to ``<display_name>.app`` inside *dist_dir*."""
        cleaned = str(display_name).strip()
        if (
            not cleaned
            or cleaned in (".", "..")
            or "/" in cleaned
            or "\\" in cleaned
            or "\x00" in cleaned
        ):
            raise ValueError(
                f"非法的 macOS display_name（必须为单层安全文件名）: {display_name!r}"
            )

        dist_root = dist_dir.resolve()
        renamed_app = dist_dir / f"{cleaned}.app"
        try:
            resolved_target = renamed_app.resolve()
        except OSError as exc:
            raise ValueError(f"无法解析目标应用路径: {renamed_app}") from exc
        if resolved_target.parent != dist_root:
            raise ValueError(
                f"非法的 macOS display_name（目标路径越出构建目录）: {display_name!r}"
            )

        if renamed_app.exists():
            # On case-insensitive APFS/HFS+, e.g. myapp.app -> MyApp.app refers to the same inode.
            # Never rmtree the source bundle; use a two-step rename via a temp name instead.
            if os.path.samefile(app_path, renamed_app):
                temp_app = dist_dir / f".{app_path.stem}.rename-{uuid.uuid4().hex[:8]}.app"
                app_path.rename(temp_app)
                temp_app.rename(renamed_app)
            elif renamed_app.is_dir():
                shutil.rmtree(renamed_app)
                app_path.rename(renamed_app)
            else:
                renamed_app.unlink()
                app_path.rename(renamed_app)
        else:
            app_path.rename(renamed_app)

        if self.verbose:
            logutil.info(f"已重命名应用包: {app_path.name} -> {renamed_app.name}")
        return renamed_app

    def _write_localized_display_name(
        self, app_path: Path, display_name: str
    ) -> None:
        # Launchpad requires .lproj InfoPlist.strings to honor CFBundleDisplayName.
        resources_dir = app_path / "Contents" / "Resources"
        escaped_name = display_name.replace('"', '\\"')
        content = (
            f'"CFBundleDisplayName" = "{escaped_name}";\n'
            f'"CFBundleName" = "{escaped_name}";\n'
        )
        for locale_dir in ("zh-Hans.lproj", "en.lproj", "Base.lproj"):
            target_dir = resources_dir / locale_dir
            target_dir.mkdir(parents=True, exist_ok=True)
            (target_dir / "InfoPlist.strings").write_text(content, encoding="utf-8")

    def _update_info_plist(self, app_path: Path, config_manager) -> bool:
        macos_config = _extract_macos_config(config_manager)
        if not macos_config:
            return True
        return self.info_plist_updater.update_app_info_plist(app_path, macos_config)

    def _sign_app(self, app_path: Path, project_dir: Path) -> None:
        if not self.macos_codesigner.check_codesign_available():
            raise RuntimeError("codesign 不可用，无法完成 macOS 代码签名")
        entitlements_path = self._find_entitlements_file(
            app_path, project_dir, self._active_config
        )
        identity = resolve_codesign_identity(self._active_config)
        nested_targets = self._resolve_nested_codesign_targets(
            app_path, project_dir, self._active_config
        )
        kwargs: Dict[str, Any] = {}
        if identity:
            kwargs["identity"] = identity
        if nested_targets:
            kwargs["nested_targets"] = nested_targets

        sign_ok = self.macos_codesigner.sign_app_with_entitlements(
            app_path, entitlements_path, **kwargs
        )
        if not sign_ok:
            mode = identity or "ad-hoc"
            raise RuntimeError(
                f"macOS 代码签名失败 ({mode})，已中止以避免发布签名损坏的应用"
            )

    @staticmethod
    def _resolve_nested_codesign_targets(
        app_path: Path, project_dir: Path, config_manager: Any
    ) -> List[Tuple[Path, Optional[Path]]]:
        """Resolve optional ``platforms.macos.nested_codesign`` entries for inside-out signing."""
        if config_manager is None:
            return []
        macos_cfg = _extract_macos_config(config_manager)
        raw_entries = macos_cfg.get("nested_codesign") if isinstance(macos_cfg, dict) else None
        if not isinstance(raw_entries, list) or not raw_entries:
            return []

        app_root = app_path.resolve()
        project_root = Path(project_dir)
        resolved: List[Tuple[Path, Optional[Path]]] = []
        for entry in raw_entries:
            if isinstance(entry, str) and entry.strip():
                rel_path = entry.strip()
                ent_raw = None
            elif isinstance(entry, dict) and isinstance(entry.get("path"), str):
                rel_path = entry["path"].strip()
                ent_raw = entry.get("entitlements")
            else:
                continue

            if not rel_path:
                continue
            target = (app_path / rel_path).resolve()
            try:
                target.relative_to(app_root)
            except ValueError as exc:
                raise ValueError(
                    f"nested_codesign 目标路径越出 .app 包范围: {rel_path}"
                ) from exc

            ent_path: Optional[Path] = None
            if isinstance(ent_raw, str) and ent_raw.strip():
                ent_path = resolve_against_project(ent_raw.strip(), project_root)
                if not ent_path.is_file():
                    raise FileNotFoundError(
                        f"nested_codesign 指定的 entitlements 文件不存在: {ent_path}"
                    )
            resolved.append((target, ent_path))
        return resolved

    @staticmethod
    def _extract_configured_entitlements(config_manager: Any) -> Optional[str]:
        if config_manager is None:
            return None
        macos_cfg = _extract_macos_config(config_manager)
        macos_py = macos_cfg.get("pyinstaller") if isinstance(macos_cfg, dict) else None
        merged = getattr(config_manager, "merged_config", None)
        raw = getattr(config_manager, "raw_config", None)
        merged_py = merged.get("pyinstaller") if isinstance(merged, dict) else None
        raw_py = raw.get("pyinstaller") if isinstance(raw, dict) else None

        candidates = (
            macos_py.get("osx_entitlements_file") if isinstance(macos_py, dict) else None,
            merged_py.get("osx_entitlements_file") if isinstance(merged_py, dict) else None,
            merged.get("osx_entitlements_file") if isinstance(merged, dict) else None,
            raw_py.get("osx_entitlements_file") if isinstance(raw_py, dict) else None,
            raw.get("osx_entitlements_file") if isinstance(raw, dict) else None,
        )
        for candidate in candidates:
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
        return None

    @classmethod
    def _find_entitlements_file(
        cls,
        app_path: Path,
        project_dir: Path,
        config_manager: Any = None,
    ) -> Optional[Path]:
        project_root = Path(project_dir)
        configured = cls._extract_configured_entitlements(config_manager)
        if configured:
            configured_path = resolve_against_project(configured, project_root)
            if configured_path.is_file():
                return configured_path

        for candidate in (
            project_root / "entitlements.plist",
            project_root / "build" / "entitlements.plist",
            app_path / "Contents" / "entitlements.plist",
        ):
            if candidate.is_file():
                return candidate
        return None

    def _verify_info_plist(self, app_path: Path, config_manager) -> bool:
        info_plist_path = app_path / "Contents" / "Info.plist"
        if not info_plist_path.is_file():
            logutil.warn(f"Info.plist 不存在: {info_plist_path}")
            return False

        try:
            with open(info_plist_path, "rb") as handle:
                plist_data = plistlib.load(handle)
        except (OSError, plistlib.InvalidFileException) as exc:
            logutil.warn(f"读取 Info.plist 失败: {exc}")
            return False

        macos_config = _extract_macos_config(config_manager)
        missing = [
            plist_key
            for cfg_key, plist_key in CONFIG_TO_PLIST_MAPPING.items()
            if cfg_key in macos_config and plist_key not in plist_data
        ]
        if missing:
            logutil.warn(f"Info.plist 缺少权限描述键: {', '.join(missing)}")
            return False
        return True

    def _verify_code_signature(self, app_path: Path) -> bool:
        if hasattr(self.macos_codesigner, "verify_app_signature"):
            return bool(self.macos_codesigner.verify_app_signature(app_path))

        encoding = locale.getpreferredencoding(False) or "utf-8"
        try:
            result = subprocess.run(
                ["codesign", "--verify", "--deep", "--strict", str(app_path)],
                capture_output=True,
                text=True,
                encoding=encoding,
                errors="replace",
            )
        except OSError as exc:
            logutil.error(f"执行 codesign 校验失败: {exc}")
            return False

        if result.returncode != 0:
            logutil.error(f"代码签名校验未通过: {result.stderr.strip()}")
            return False
        return True
