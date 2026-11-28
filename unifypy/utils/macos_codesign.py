#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS code signing helper supporting ad-hoc and Developer ID identities."""

import os
import plistlib
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

from unifypy.core import logutil
from unifypy.core.config import extract_platform_section

from .command_runner import get_subprocess_encoding


def resolve_codesign_identity(config_or_manager: Any = None) -> Optional[str]:
    """Resolve a real macOS signing identity (excluding ad-hoc ``'-'``).

    Precedence (highest to lowest):
        1. ``UNIFYPY_CODESIGN_IDENTITY`` environment variable
        2. ``macos.codesign_identity`` (root or under ``platforms``)
        3. ``macos.pyinstaller.codesign_identity``
        4. Top-level ``pyinstaller.codesign_identity`` / ``codesign_identity``
    """
    env_identity = (os.environ.get("UNIFYPY_CODESIGN_IDENTITY") or "").strip()
    if env_identity and env_identity != "-":
        return env_identity

    raw_dict: Dict[str, Any] = {}
    macos_section: Dict[str, Any] = {}

    if isinstance(config_or_manager, dict):
        raw_dict = config_or_manager
        macos_section = extract_platform_section(raw_dict, "macos")
    elif config_or_manager is not None:
        if hasattr(config_or_manager, "get_platform_config"):
            section = config_or_manager.get_platform_config("macos")
            if isinstance(section, dict):
                macos_section = section
        raw_dict = (
            getattr(config_or_manager, "merged_config", None)
            or getattr(config_or_manager, "raw_config", None)
            or {}
        )
        if not macos_section and isinstance(raw_dict, dict):
            macos_section = extract_platform_section(raw_dict, "macos")

    candidates = [
        macos_section.get("codesign_identity"),
        (macos_section.get("pyinstaller") or {}).get("codesign_identity")
        if isinstance(macos_section.get("pyinstaller"), dict)
        else None,
        (raw_dict.get("pyinstaller") or {}).get("codesign_identity")
        if isinstance(raw_dict.get("pyinstaller"), dict)
        else None,
        raw_dict.get("codesign_identity"),
    ]
    for candidate in candidates:
        if isinstance(candidate, str):
            cleaned = candidate.strip()
            if cleaned and cleaned != "-":
                return cleaned
    return None


class MacOSCodeSigner:
    """Sign macOS ``.app`` bundles and ``.dmg`` artifacts with hardened runtime."""

    def __init__(self, verbose: bool = False):
        self.codesign_path: Optional[str] = None
        self.verbose: bool = verbose

    def check_codesign_available(self) -> bool:
        for candidate in ("/usr/bin/codesign", shutil.which("codesign")):
            if candidate and os.path.exists(candidate):
                self.codesign_path = candidate
                return True
        return False

    def sign_app_with_entitlements(
        self,
        app_path: Path,
        entitlements_path: Optional[Path] = None,
        identity: Optional[str] = None,
    ) -> bool:
        if not app_path.exists() or not app_path.name.endswith(".app"):
            logutil.error(f"无效的 .app 包: {app_path}")
            return False

        codesign_bin = self.codesign_path or "codesign"
        sign_identity = (identity or "").strip() or "-"
        is_developer_id = sign_identity != "-"

        self._strip_existing_signature(app_path, codesign_bin)

        cmd = [
            codesign_bin,
            "--force",
            "--deep",
            "--sign",
            sign_identity,
            "--options",
            "runtime",
        ]
        # Apple Notarization requires a secure timestamp for Developer ID signatures.
        if is_developer_id:
            cmd.append("--timestamp")
        if entitlements_path and entitlements_path.is_file():
            cmd.extend(["--entitlements", str(entitlements_path)])
        cmd.append(str(app_path))

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding=get_subprocess_encoding(),
                errors="replace",
                check=False,
            )
        except OSError as exc:
            logutil.error(f"调用 codesign 异常: {exc}")
            return False

        if result.returncode == 0:
            if self.verbose:
                mode = sign_identity if is_developer_id else "ad-hoc"
                logutil.info(f"已完成 macOS 代码签名 ({mode}): {app_path.name}")
            return True

        logutil.error(f"代码签名失败: {result.stderr.strip()}")
        self._ensure_main_executable_mode(app_path)
        return False

    def sign_artifact(self, artifact_path: Path, identity: str) -> bool:
        """Sign a distributable macOS artifact (e.g. ``.dmg``) with a Developer ID identity."""
        sign_identity = (identity or "").strip()
        if not sign_identity or sign_identity == "-":
            return True
        if not artifact_path.exists():
            logutil.error(f"待签名产物不存在: {artifact_path}")
            return False

        codesign_bin = self.codesign_path or "codesign"
        cmd = [
            codesign_bin,
            "--force",
            "--timestamp",
            "--sign",
            sign_identity,
            str(artifact_path),
        ]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding=get_subprocess_encoding(),
                errors="replace",
                check=False,
            )
        except OSError as exc:
            logutil.error(f"调用 codesign 签名产物异常: {exc}")
            return False

        if result.returncode == 0:
            if self.verbose:
                logutil.info(f"已完成产物签名 ({sign_identity}): {artifact_path.name}")
            return True

        logutil.error(f"产物签名失败 ({artifact_path.name}): {result.stderr.strip()}")
        return False

    def _strip_existing_signature(self, app_path: Path, codesign_bin: str) -> None:
        main_exe = self._find_main_executable(app_path)
        if not main_exe:
            return
        try:
            subprocess.run(
                [codesign_bin, "--remove-signature", str(main_exe)],
                capture_output=True,
                encoding=get_subprocess_encoding(),
                errors="replace",
                check=False,
            )
        except OSError:
            pass

    @staticmethod
    def _find_main_executable(app_path: Path) -> Optional[Path]:
        info_plist = app_path / "Contents" / "Info.plist"
        if info_plist.is_file():
            try:
                with open(info_plist, "rb") as handle:
                    data = plistlib.load(handle)
                exe_name = data.get("CFBundleExecutable")
                if exe_name:
                    candidate = app_path / "Contents" / "MacOS" / str(exe_name)
                    if candidate.is_file():
                        return candidate
            except (OSError, plistlib.InvalidFileException):
                pass

        macos_dir = app_path / "Contents" / "MacOS"
        if macos_dir.is_dir():
            for child in macos_dir.iterdir():
                if child.is_file() and not child.name.startswith("."):
                    return child
        return None

    def _ensure_main_executable_mode(self, app_path: Path) -> None:
        main_exe = self._find_main_executable(app_path)
        if main_exe and main_exe.is_file():
            try:
                os.chmod(main_exe, 0o755)
            except OSError as exc:
                logutil.warn(f"设置主程序可执行权限失败: {exc}")
