#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Host platform, CPU architecture, and installer filename conventions."""

import locale
import platform
import subprocess
from pathlib import Path
from typing import Optional

from unifypy.core.platforms import normalize_arch, normalize_platform

# Short platform prefixes used in modern artifact keys (e.g. mac-arm64, win-x64).
_PLATFORM_SHORT = {
    "windows": "win",
    "macos": "mac",
    "linux": "linux",
}

# Format-specific architecture identifiers expected by native package managers.
_FORMAT_ARCH_MAP = {
    "x64": {
        "deb": "amd64",
        "rpm": "x86_64",
        "appimage": "x86_64",
        "dmg": "x86_64",
        "exe": "x86_64",
        "msi": "x86_64",
    },
    "arm64": {
        "deb": "arm64",
        "rpm": "aarch64",
        "appimage": "aarch64",
        "dmg": "aarch64",
        "exe": "aarch64",
        "msi": "aarch64",
    },
}


class EnvironmentManager:
    """Detect host OS/architecture and format platform-appropriate artifact names."""

    def __init__(self, project_dir: str):
        self.project_dir: Path = Path(project_dir).resolve()
        self.current_platform: str = normalize_platform()
        self.current_arch: str = platform.machine().lower()
        self.normalized_arch: str = normalize_arch(self.current_arch)
        self.c_runtime: Optional[str] = (
            self._detect_linux_libc() if self.current_platform == "linux" else None
        )
        self.internal_key: str = self._build_internal_key()

    def _detect_linux_libc(self) -> str:
        """Detect Linux C runtime ('musl' on Alpine-like systems, else 'glibc')."""
        try:
            result = subprocess.run(
                ["ldd", "--version"],
                capture_output=True,
                text=True,
                encoding=locale.getpreferredencoding(False) or "utf-8",
                errors="replace",
                timeout=5,
            )
            combined = f"{result.stdout}\n{result.stderr}".lower()
            if "musl" in combined:
                return "musl"
            return "glibc"
        except (OSError, subprocess.SubprocessError):
            try:
                if any(Path("/lib").glob("libc.musl*")):
                    return "musl"
            except OSError:
                pass
            return "glibc"

    def _build_internal_key(self) -> str:
        short_os = _PLATFORM_SHORT.get(self.current_platform, self.current_platform)
        if self.current_platform == "linux" and self.c_runtime:
            return f"{short_os}-{self.normalized_arch}-{self.c_runtime}"
        return f"{short_os}-{self.normalized_arch}"

    def get_internal_key(self) -> str:
        return self.internal_key

    def get_arch_for_format(self, format_type: str) -> str:
        """Return the architecture label required by *format_type* (64-bit only)."""
        arch_table = _FORMAT_ARCH_MAP.get(self.normalized_arch)
        if arch_table is None:
            raise ValueError(f"不支持的架构: {self.normalized_arch}")
        default_arch = "x86_64" if self.normalized_arch == "x64" else "arm64"
        return arch_table.get(format_type, default_arch)

    def get_modern_filename(self, app_name: str, version: str, format_type: str) -> str:
        """Format artifact filename with short OS/arch key (e.g. app-1.0.0-mac-arm64.dmg)."""
        return f"{app_name}-{version}-{self.internal_key}.{format_type}"

    def get_legacy_format_filename(
        self, app_name: str, version: str, format_type: str
    ) -> str:
        """Format installer filename following traditional package manager conventions."""
        arch = self.get_arch_for_format(format_type)
        if format_type == "deb":
            return f"{app_name}_{version}_{arch}.deb"
        if format_type == "rpm":
            return f"{app_name}-{version}-1.{arch}.rpm"
        return f"{app_name}-{version}-{arch}.{format_type}"
