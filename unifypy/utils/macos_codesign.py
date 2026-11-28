#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS ad-hoc code signing helper for applying entitlements to .app bundles."""

import os
import plistlib
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from unifypy.core import logutil

from .command_runner import get_subprocess_encoding


class MacOSCodeSigner:
    """Sign macOS ``.app`` bundles with hardened runtime and optional entitlements."""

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
        self, app_path: Path, entitlements_path: Optional[Path] = None
    ) -> bool:
        if not app_path.exists() or not app_path.name.endswith(".app"):
            logutil.error(f"无效的 .app 包: {app_path}")
            return False

        codesign_bin = self.codesign_path or "codesign"
        self._strip_existing_signature(app_path, codesign_bin)

        cmd = [
            codesign_bin,
            "--force",
            "--deep",
            "--sign",
            "-",
            "--options",
            "runtime",
        ]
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
                logutil.info(f"已完成 macOS 代码签名: {app_path.name}")
            return True

        logutil.error(f"代码签名失败: {result.stderr.strip()}")
        self._ensure_main_executable_mode(app_path)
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
