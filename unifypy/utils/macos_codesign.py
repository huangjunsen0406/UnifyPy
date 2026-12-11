#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS code signing helper supporting ad-hoc and Developer ID identities."""

import os
import plistlib
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
    if env_identity == "-":
        return None
    if env_identity:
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
            if cleaned == "-":
                return None
            if cleaned:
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
        nested_targets: Optional[List[Tuple[Path, Optional[Path]]]] = None,
    ) -> bool:
        if not app_path.exists() or not app_path.name.endswith(".app"):
            logutil.error(f"无效的 .app 包: {app_path}")
            return False

        codesign_bin = self.codesign_path or "codesign"
        sign_identity = (identity or "").strip() or "-"
        has_real_identity = sign_identity != "-"

        use_inside_out = bool(nested_targets)
        if use_inside_out:
            for target_path, target_entitlements in nested_targets or []:
                if not target_path.exists():
                    logutil.error(f"嵌套签名目标不存在: {target_path}")
                    return False
                if not self._run_codesign_target(
                    codesign_bin=codesign_bin,
                    target_path=target_path,
                    sign_identity=sign_identity,
                    has_real_identity=has_real_identity,
                    entitlements_path=target_entitlements,
                    deep=False,
                ):
                    return False

        if self._run_codesign_target(
            codesign_bin=codesign_bin,
            target_path=app_path,
            sign_identity=sign_identity,
            has_real_identity=has_real_identity,
            entitlements_path=entitlements_path,
            deep=not use_inside_out,
        ):
            if self.verbose:
                mode = sign_identity if has_real_identity else "ad-hoc"
                logutil.info(f"已完成 macOS 代码签名 ({mode}): {app_path.name}")
            return True

        self._ensure_main_executable_mode(app_path)
        return False

    @staticmethod
    def _run_codesign_target(
        *,
        codesign_bin: str,
        target_path: Path,
        sign_identity: str,
        has_real_identity: bool,
        entitlements_path: Optional[Path],
        deep: bool,
    ) -> bool:
        cmd = [codesign_bin, "--force"]
        if deep:
            cmd.append("--deep")
        cmd.extend(["--sign", sign_identity])
        # Hardened runtime & secure timestamp are for real certificates (e.g. Developer ID).
        # Ad-hoc ("-") signatures must not force hardened runtime, which triggers Library
        # Validation without a shared certificate Team ID and crashes PyInstaller apps on launch.
        if has_real_identity:
            cmd.extend(["--options", "runtime", "--timestamp"])
        if entitlements_path and entitlements_path.is_file():
            cmd.extend(["--entitlements", str(entitlements_path)])
        cmd.append(str(target_path))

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
            logutil.error(f"调用 codesign 异常 ({target_path.name}): {exc}")
            return False

        if result.returncode != 0:
            logutil.error(
                f"代码签名失败 ({target_path.name}): {result.stderr.strip()}"
            )
            return False
        return True

    def verify_app_signature(self, app_path: Path) -> bool:
        """Strictly verify a signed ``.app`` bundle via ``codesign --verify --deep --strict``."""
        if not app_path.exists() or not app_path.name.endswith(".app"):
            logutil.error(f"无效的 .app 包: {app_path}")
            return False

        codesign_bin = self.codesign_path or "codesign"
        cmd = [codesign_bin, "--verify", "--deep", "--strict", str(app_path)]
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
            logutil.error(f"执行 codesign 校验异常: {exc}")
            return False

        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            logutil.error(f"代码签名校验未通过 ({app_path.name}): {detail}")
            return False
        return True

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
