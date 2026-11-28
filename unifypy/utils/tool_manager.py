#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Third-party packaging tool lookup, caching, and hash-verified auto-installation."""

import os
import platform as _platform
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from unifypy.core import logutil
from unifypy.core.platforms import normalize_arch, normalize_platform
from unifypy.utils.cache_manager import CacheManager
from unifypy.utils.paths import CREATE_DMG_SCRIPT

from .tool_assets import APPIMAGETOOL_ASSETS, APPIMAGETOOL_RELEASE
from .tool_download import download_file, safe_extract_zip

__all__ = [
    "ToolManager",
    "APPIMAGETOOL_ASSETS",
    "APPIMAGETOOL_RELEASE",
]

_INNO_COMMON_PATHS = (
    r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    r"C:\Program Files\Inno Setup 6\ISCC.exe",
    r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe",
    r"C:\Program Files\Inno Setup 5\ISCC.exe",
)

_INNO_REGISTRY_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 5_is1",
    r"SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
    r"SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 5_is1",
)

_FORMAT_TO_TOOL_NAME = {
    "deb": "dpkg-deb",
    "rpm": "rpmbuild",
    "appimage": "appimagetool",
    "dmg": "create-dmg",
    "inno_setup": "inno-setup",
    "exe": "inno-setup",
}

_PLATFORM_TOOL_CATALOG: Dict[str, List[Dict[str, Any]]] = {
    "windows": [
        {
            "name": "inno-setup",
            "display_name": "Inno Setup",
            "description": "Windows 安装包编译工具 (ISCC.exe)",
            "download_url": "https://jrsoftware.org/isdl.php",
            "install_instructions": [
                "1. 下载并安装 Inno Setup 6",
                "2. 将安装目录加入 PATH，或在配置中设置 inno_setup_path",
            ],
            "config_example": '"inno_setup_path": "C:\\\\Program Files (x86)\\\\Inno Setup 6\\\\ISCC.exe"',
        }
    ],
    "macos": [
        {
            "name": "create-dmg",
            "display_name": "create-dmg",
            "description": "macOS DMG 磁盘映像构建工具 (内置)",
            "download_url": "https://github.com/create-dmg/create-dmg",
            "install_instructions": ["UnifyPy 已内置 create-dmg，无需手动安装"],
        }
    ],
    "linux": [
        {
            "name": "dpkg-deb",
            "display_name": "dpkg-deb",
            "description": "Debian/Ubuntu DEB 打包工具",
            "download_url": "系统包管理器提供 (dpkg-dev)",
            "install_instructions": ["Debian/Ubuntu: sudo apt-get update && sudo apt-get install -y dpkg-dev"],
        },
        {
            "name": "rpmbuild",
            "display_name": "rpmbuild",
            "description": "RHEL/Fedora RPM 打包工具",
            "download_url": "系统包管理器提供 (rpm-build)",
            "install_instructions": [
                "RHEL/Fedora: sudo dnf install -y rpm-build",
                "Debian/Ubuntu: sudo apt-get install -y rpm",
            ],
        },
        {
            "name": "appimagetool",
            "display_name": "appimagetool",
            "description": "Linux AppImage 便携包构建工具",
            "download_url": "https://github.com/AppImage/appimagetool/releases",
            "install_instructions": [
                "下载对应架构的 appimagetool，赋予可执行权限并放入 PATH",
            ],
        },
    ],
}


def _default_tools_cache_dir(platform_name: str) -> Path:
    if platform_name == "macos":
        base = Path.home() / "Library" / "Caches" / "unifypy"
    elif platform_name == "windows":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "unifypy"
    else:
        base = Path.home() / ".cache" / "unifypy"
    return base / "tools"


class ToolManager:
    """Locate, cache, and optionally install host packaging tools."""

    def __init__(
        self,
        tools_dir: Optional[str] = None,
        allow_auto_install: bool = True,
        project_dir: Optional[str] = None,
        cache_manager: Optional[CacheManager] = None,
    ):
        self.allow_auto_install: bool = allow_auto_install
        self.current_platform: str = normalize_platform()
        arch = normalize_arch()
        self.current_arch: str = "x86_64" if arch == "x64" else "arm64"

        self.tools_dir: Path = (
            Path(tools_dir).resolve()
            if tools_dir
            else _default_tools_cache_dir(self.current_platform)
        )
        self.tools_dir.mkdir(parents=True, exist_ok=True)

        resolved_project = Path(project_dir).resolve() if project_dir else Path.cwd()
        self.cache_manager: CacheManager = cache_manager or CacheManager(
            str(resolved_project)
        )
        self._resolved_paths: Dict[str, str] = {}

    def resolve_tool_path(
        self, tool_name: str, build_config: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """Locate *tool_name* once and memoize its executable path."""
        if tool_name == "inno-setup" and build_config:
            configured = build_config.get("inno_setup_path")
            if configured and os.path.exists(configured):
                self._resolved_paths[tool_name] = configured
                return configured

        cached = self._resolved_paths.get(tool_name)
        if cached and os.path.exists(cached):
            return cached

        resolved = self._probe_tool_path(tool_name)
        if resolved:
            self._resolved_paths[tool_name] = resolved
        return resolved

    def _probe_tool_path(self, tool_name: str) -> Optional[str]:
        if tool_name == "create-dmg":
            return self._resolve_bundled_create_dmg()
        if tool_name == "inno-setup":
            return self._probe_inno_setup()

        cached_binary = self.tools_dir / tool_name
        if cached_binary.is_file() and os.access(cached_binary, os.X_OK):
            return str(cached_binary)
        return shutil.which(tool_name)

    def _resolve_bundled_create_dmg(self) -> Optional[str]:
        if self.current_platform != "macos" or not CREATE_DMG_SCRIPT.is_file():
            return None
        if not os.access(CREATE_DMG_SCRIPT, os.X_OK):
            try:
                os.chmod(CREATE_DMG_SCRIPT, 0o755)
            except OSError:
                return None
        return str(CREATE_DMG_SCRIPT)

    @staticmethod
    def _probe_inno_setup() -> Optional[str]:
        from_path = shutil.which("ISCC.exe")
        if from_path:
            return from_path

        try:
            import winreg

            for key_path in _INNO_REGISTRY_KEYS:
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                        install_dir, _ = winreg.QueryValueEx(key, "InstallLocation")
                        if install_dir:
                            candidate = os.path.join(install_dir, "ISCC.exe")
                            if os.path.exists(candidate):
                                return candidate
                except OSError:
                    continue
        except ImportError:
            pass

        for common_path in _INNO_COMMON_PATHS:
            if os.path.exists(common_path):
                return common_path
        return None

    def check_tool_available(
        self, tool_name: str, config: Optional[Dict[str, Any]] = None
    ) -> bool:
        return self.resolve_tool_path(tool_name, config) is not None

    def ensure_tool(
        self, tool_name: str, config: Optional[Dict[str, Any]] = None
    ) -> str:
        """Return executable path for *tool_name*, or raise ``RuntimeError`` with guidance."""
        if tool_name == "create-dmg":
            if self.current_platform != "macos":
                raise ValueError(f"create-dmg 不支持当前平台: {self.current_platform}")
            resolved = self.resolve_tool_path("create-dmg")
            if not resolved:
                raise RuntimeError(f"内置 create-dmg 不可用: {CREATE_DMG_SCRIPT}")
            return resolved

        if tool_name == "inno-setup":
            if self.current_platform != "windows":
                raise ValueError(f"inno-setup 不支持当前平台: {self.current_platform}")
            resolved = self.resolve_tool_path("inno-setup", config)
            if resolved:
                return resolved
            logutil.warn(
                "未找到 Inno Setup (ISCC.exe)。请从 https://jrsoftware.org/isdl.php 手动安装，"
                "或在 build.json 中设置 inno_setup_path。"
            )
            raise RuntimeError("未找到 Inno Setup (ISCC.exe)，请手动安装后重试")

        resolved = self.resolve_tool_path(tool_name, config)
        if resolved:
            return resolved
        raise ValueError(f"不支持或未找到工具: {tool_name}")

    def get_required_tools_for_platform(
        self, platform_name: str, format_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        all_tools = _PLATFORM_TOOL_CATALOG.get(platform_name, [])
        if not format_type:
            return list(all_tools)
        mapped_tool = _FORMAT_TO_TOOL_NAME.get(format_type, format_type)
        return [tool for tool in all_tools if tool["name"] == mapped_tool]

    def _download_file(
        self,
        url: str,
        target_path: Path,
        expected_sha256: Optional[str] = None,
    ) -> None:
        download_file(url, Path(target_path), expected_sha256=expected_sha256)

    @staticmethod
    def _safe_extract_zip(zip_ref: zipfile.ZipFile, extract_dir: Path) -> None:
        safe_extract_zip(zip_ref, extract_dir)

    def auto_install_tool(self, tool_name: str) -> bool:
        """Attempt to auto-install *tool_name* when ``allow_auto_install`` is enabled."""
        if not self.allow_auto_install or tool_name == "inno-setup":
            return False

        installers = {
            "appimagetool": self._auto_install_appimagetool,
            "dpkg-deb": self._auto_install_dpkg_deb,
            "rpmbuild": self._auto_install_rpmbuild,
        }
        installer = installers.get(tool_name)
        if not installer:
            return False

        try:
            installed = installer()
        except Exception:
            return False

        if installed:
            self._resolved_paths.pop(tool_name, None)
        return installed

    def _auto_install_appimagetool(self) -> bool:
        raw_arch = _platform.machine()
        asset = APPIMAGETOOL_ASSETS.get(raw_arch)
        if not asset:
            raise RuntimeError(f"不支持的架构 {raw_arch}：无法自动下载 appimagetool")

        expected_sha256 = asset.get("sha256")
        if not expected_sha256:
            raise RuntimeError("appimagetool 缺少内置 SHA256 校验值，拒绝自动下载执行")

        target = self.tools_dir / "appimagetool"
        self._download_file(asset["url"], target, expected_sha256=expected_sha256)
        os.chmod(target, 0o755)
        os.environ["PATH"] = f"{self.tools_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        return shutil.which("appimagetool") is not None

    def _auto_install_dpkg_deb(self) -> bool:
        commands = (
            ["sudo", "apt-get", "install", "-y", "dpkg-dev"],
            ["sudo", "dnf", "install", "-y", "dpkg"],
        )
        return self._run_package_install(commands, "dpkg-deb")

    def _auto_install_rpmbuild(self) -> bool:
        commands = (
            ["sudo", "apt-get", "install", "-y", "rpm"],
            ["sudo", "dnf", "install", "-y", "rpm-build"],
            ["sudo", "yum", "install", "-y", "rpm-build"],
        )
        return self._run_package_install(commands, "rpmbuild")

    @staticmethod
    def _run_package_install(commands, binary_name: str) -> bool:
        for cmd in commands:
            try:
                result = subprocess.run(cmd, capture_output=True, timeout=120)
                if result.returncode == 0 and shutil.which(binary_name) is not None:
                    return True
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue
        return False
