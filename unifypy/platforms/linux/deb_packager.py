#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Debian/Ubuntu (.deb) installer packager using dpkg-deb."""

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from ..base import BasePackager
from .common import (
    copy_application_payload,
    detect_main_executable,
    render_desktop_entry,
    render_launcher_script,
)

# Debian policy: lowercase alphanumerics, starting with alphanumeric, then [a-z0-9+.-].
_DEB_PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]*$")


def is_valid_deb_package_name(name: str) -> bool:
    """Return True if *name* conforms to Debian package naming rules."""
    return bool(name and _DEB_PACKAGE_RE.match(name))


class DEBPackager(BasePackager):
    """Build ``.deb`` packages for Debian/Ubuntu distributions."""

    def get_supported_formats(self) -> List[str]:
        return ["deb"]

    def _resolve_package_name(self, deb_options: Dict[str, Any]) -> str:
        raw_name = deb_options.get("package") or self.config.get("name") or "myapp"
        return str(raw_name).lower()

    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        if not self.can_package_format(format_type):
            if self.progress:
                self.progress.on_error(
                    ValueError(f"不支持的格式: {format_type}"), self.stage_name
                )
            return False

        deb_options = self.get_format_config("deb")
        with tempfile.TemporaryDirectory() as temp_dir:
            build_root = Path(temp_dir) / "build"
            debian_dir = build_root / "DEBIAN"
            debian_dir.mkdir(parents=True)

            self._stage_application(source_path, build_root, deb_options)
            self._write_control_file(debian_dir, deb_options)
            self._write_maintainer_scripts(debian_dir, deb_options)
            self._write_desktop_assets(build_root, deb_options)

            return self._run_dpkg_deb(build_root, output_path)

    def _stage_application(
        self, source_path: Path, build_root: Path, deb_options: Dict[str, Any]
    ) -> None:
        app_name = self.config.get("name", "myapp")
        package_name = self._resolve_package_name(deb_options)
        install_dir = build_root / "opt" / package_name

        main_exe = detect_main_executable(source_path, app_name)
        copy_application_payload(source_path, install_dir, executable_name=main_exe)

        bin_dir = build_root / "usr" / "local" / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        launcher = bin_dir / package_name
        launcher.write_text(
            render_launcher_script(f"/opt/{package_name}", main_exe), encoding="utf-8"
        )
        launcher.chmod(0o755)

    def _write_control_file(
        self, debian_dir: Path, deb_options: Dict[str, Any]
    ) -> None:
        package_name = self._resolve_package_name(deb_options)
        version = self.config.get("version", "1.0.0")
        display_name = self.config.get("display_name") or self.config.get(
            "name", package_name
        )
        arch = self.env_manager.get_arch_for_format("deb")
        maintainer = deb_options.get("maintainer") or self.config.get(
            "publisher", "Unknown <unknown@example.com>"
        )

        description = (
            deb_options["description"]
            if "description" in deb_options and deb_options["description"] is not None
            else (self.config.get("description") or display_name)
        )
        homepage = (
            deb_options["homepage"]
            if "homepage" in deb_options and deb_options["homepage"] is not None
            else (self.config.get("homepage") or self.config.get("url"))
        )

        lines = [
            f"Package: {package_name}",
            f"Version: {version}",
            f"Section: {deb_options.get('section', 'utils')}",
            f"Priority: {deb_options.get('priority', 'optional')}",
            f"Architecture: {arch}",
            f"Maintainer: {maintainer}",
            f"Description: {description}",
        ]

        relation_fields = (
            ("depends", "Depends"),
            ("conflicts", "Conflicts"),
            ("recommends", "Recommends"),
            ("suggests", "Suggests"),
        )
        for cfg_key, header_name in relation_fields:
            raw_val = deb_options.get(cfg_key)
            if not raw_val:
                continue
            formatted = ", ".join(raw_val) if isinstance(raw_val, list) else str(raw_val)
            lines.append(f"{header_name}: {formatted}")

        if homepage:
            lines.append(f"Homepage: {homepage}")

        (debian_dir / "control").write_text("\n".join(lines) + "\n", encoding="utf-8")

    @staticmethod
    def _write_maintainer_scripts(
        debian_dir: Path, deb_options: Dict[str, Any]
    ) -> None:
        for script_name in ("preinst", "postinst", "prerm", "postrm"):
            script_body = deb_options.get(f"{script_name}_script")
            if not script_body:
                continue
            script_file = debian_dir / script_name
            script_file.write_text(f"#!/bin/bash\n{script_body}", encoding="utf-8")
            script_file.chmod(0o755)

    def _write_desktop_assets(
        self, build_root: Path, deb_options: Dict[str, Any]
    ) -> None:
        if not deb_options.get("create_desktop_file", True):
            return

        package_name = self._resolve_package_name(deb_options)
        display_name = self.config.get("display_name") or self.config.get(
            "name", package_name
        )
        apps_dir = build_root / "usr" / "share" / "applications"
        apps_dir.mkdir(parents=True, exist_ok=True)

        comment = (
            deb_options["description"]
            if "description" in deb_options and deb_options["description"] is not None
            else (self.config.get("description") or display_name)
        )
        desktop_body = render_desktop_entry(
            display_name=display_name,
            exec_command=f"/usr/local/bin/{package_name}",
            working_dir=f"/opt/{package_name}",
            icon_name=package_name,
            comment=comment,
            categories=deb_options.get("categories", "Utility;"),
            terminal=bool(deb_options.get("terminal", False)),
        )
        (apps_dir / f"{package_name}.desktop").write_text(
            desktop_body, encoding="utf-8"
        )

        icon_path = (
            deb_options.get("icon")
            if "icon" in deb_options
            else self.config.get("icon")
        )
        if icon_path and os.path.exists(icon_path):
            pixmaps_dir = build_root / "usr" / "share" / "pixmaps"
            pixmaps_dir.mkdir(parents=True, exist_ok=True)
            ext = Path(icon_path).suffix
            shutil.copy2(icon_path, pixmaps_dir / f"{package_name}{ext}")

    def _run_dpkg_deb(self, build_root: Path, output_path: Path) -> bool:
        self.ensure_output_dir(output_path)
        ok = self.runner.run_command(
            ["dpkg-deb", "--build", str(build_root), str(output_path)],
            self.stage_name,
            "构建 DEB 安装包",
            80,
            shell=False,
        )
        if ok and output_path.exists():
            return True
        if self.progress:
            self.progress.on_error(
                RuntimeError(f"DEB 包生成失败: {output_path}"), self.stage_name
            )
        return False

    def validate_config(self, format_type: str) -> List[str]:
        errors: List[str] = []
        deb_options = self.get_format_config("deb")

        package_name = (
            deb_options.get("package") or self.config.get("name") or ""
        ).lower()
        if not is_valid_deb_package_name(package_name):
            errors.append(
                f"无效的 DEB 包名: {package_name!r} (须匹配 ^[a-z0-9][a-z0-9+.-]*$)"
            )

        if not (deb_options.get("maintainer") or self.config.get("publisher")):
            errors.append("DEB 配置缺少必需字段: maintainer（或全局 publisher）")

        icon_path = (
            deb_options.get("icon")
            if "icon" in deb_options
            else self.config.get("icon")
        )
        if icon_path and not os.path.exists(icon_path):
            errors.append(f"图标文件不存在: {icon_path}")

        if shutil.which("dpkg-deb") is None:
            errors.append("dpkg-deb 未安装，请运行: sudo apt-get install dpkg-dev")

        return errors
