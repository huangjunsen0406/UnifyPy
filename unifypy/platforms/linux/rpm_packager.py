#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RHEL/Fedora/CentOS (.rpm) installer packager using rpmbuild."""

import datetime
import os
import shutil
import tarfile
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

_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _rpm_changelog_date(date_val: datetime.date = None) -> str:
    """Format an English RPM changelog date without mutating process-global locale."""
    today = date_val or datetime.date.today()
    return f"{_WEEKDAYS[today.weekday()]} {_MONTHS[today.month - 1]} {today.day:02d} {today.year}"


class RPMPackager(BasePackager):
    """Build ``.rpm`` packages via ``rpmbuild``."""

    def get_supported_formats(self) -> List[str]:
        return ["rpm"]

    def _resolve_summary(self, rpm_options: Dict[str, Any]) -> str:
        if "summary" in rpm_options and rpm_options["summary"] is not None:
            return str(rpm_options["summary"])
        return str(
            self.config.get("description")
            or self.config.get("display_name")
            or self.config.get("name")
            or ""
        )

    def _resolve_license(self, rpm_options: Dict[str, Any]) -> str:
        if "license" in rpm_options and rpm_options["license"] is not None:
            return str(rpm_options["license"])
        global_license = self.config.get("license")
        if not global_license:
            return ""
        if os.path.isfile(str(global_license)):
            return f"See {Path(str(global_license)).name}"
        return str(global_license)

    def _resolve_icon(self, rpm_options: Dict[str, Any]) -> str:
        if "icon" in rpm_options:
            return str(rpm_options.get("icon") or "")
        return str(self.config.get("icon") or "")

    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        if not self.can_package_format(format_type):
            if self.progress:
                self.progress.on_error(
                    ValueError(f"不支持的格式: {format_type}"), self.stage_name
                )
            return False

        rpm_options = self.get_format_config("rpm")
        with tempfile.TemporaryDirectory() as temp_dir:
            rpmbuild_dir = Path(temp_dir) / "rpmbuild"
            for subdir in ("BUILD", "RPMS", "SOURCES", "SPECS", "SRPMS"):
                (rpmbuild_dir / subdir).mkdir(parents=True)

            sources_dir = rpmbuild_dir / "SOURCES"
            main_exe = self._stage_source_tarball(source_path, sources_dir, rpm_options)

            rpm_pkg_name = rpm_options.get("name") or self.config.get("name", "myapp")
            spec_file = rpmbuild_dir / "SPECS" / f"{rpm_pkg_name}.spec"
            self._write_spec_file(spec_file, rpm_options, main_exe)

            return self._build_rpm_package(rpmbuild_dir, spec_file, output_path)

    def _stage_source_tarball(
        self, source_path: Path, sources_dir: Path, rpm_options: Dict[str, Any]
    ) -> str:
        package_name = rpm_options.get("name") or self.config.get("name", "myapp")
        global_name = self.config.get("name", "myapp")
        version = self.config.get("version", "1.0.0")
        tarball_path = sources_dir / f"{package_name}-{version}.tar.gz"

        main_exe = detect_main_executable(source_path, global_name)
        with tempfile.TemporaryDirectory() as staging_root:
            app_staging = Path(staging_root) / f"{package_name}-{version}"
            copy_application_payload(source_path, app_staging, executable_name=main_exe)
            with tarfile.open(tarball_path, "w:gz") as tar:
                tar.add(app_staging, arcname=f"{package_name}-{version}")

        icon_path = self._resolve_icon(rpm_options)
        if icon_path and os.path.exists(icon_path):
            shutil.copy2(icon_path, sources_dir / Path(icon_path).name)

        for extra_source in rpm_options.get("extra_sources", ()):
            if os.path.exists(extra_source):
                shutil.copy2(extra_source, sources_dir)

        return main_exe

    def _write_spec_file(
        self, spec_file: Path, rpm_options: Dict[str, Any], main_exe: str
    ) -> None:
        pkg_name = rpm_options.get("name") or self.config.get("name", "myapp")
        display_name = self.config.get("display_name") or pkg_name
        version = rpm_options.get("version") or self.config.get("version", "1.0.0")
        release = rpm_options.get("release", "1")
        arch = self.env_manager.get_arch_for_format("rpm")
        summary = self._resolve_summary(rpm_options) or display_name
        license_label = self._resolve_license(rpm_options) or "Proprietary"
        description = (
            str(rpm_options["description"])
            if "description" in rpm_options and rpm_options["description"] is not None
            else str(self.config.get("description") or summary)
        )
        url = (
            str(rpm_options["url"])
            if "url" in rpm_options and rpm_options["url"] is not None
            else str(self.config.get("url") or self.config.get("homepage") or "")
        )

        icon_path = self._resolve_icon(rpm_options)
        has_icon = bool(icon_path and os.path.exists(icon_path))
        icon_ext = Path(icon_path).suffix if has_icon else ""
        create_desktop = bool(rpm_options.get("create_desktop_file", True))

        lines = [
            "%{!?dist: %{define dist .el}}",
            "",
            f"Name:           {pkg_name}",
            f"Version:        {version}",
            f"Release:        {release}%{{?dist}}",
            f"Summary:        {summary}",
            f"License:        {license_label}",
            f"URL:            {url}",
            "Source0:        %{name}-%{version}.tar.gz",
        ]
        if has_icon:
            lines.append(f"Source1:        {Path(icon_path).name}")
        lines.append(f"BuildArch:      {arch}")

        for req in rpm_options.get("requires", ()):
            lines.append(f"Requires:       {req}")
        for build_req in rpm_options.get("build_requires", ()):
            lines.append(f"BuildRequires:  {build_req}")

        launcher_body = render_launcher_script(f"/opt/{pkg_name}", main_exe)
        lines.extend(
            [
                "",
                "%description",
                description,
                "",
                "%prep",
                "%setup -q",
                "",
                "%build",
                "",
                "%install",
                "rm -rf $RPM_BUILD_ROOT",
                f"mkdir -p $RPM_BUILD_ROOT/opt/{pkg_name}",
                "mkdir -p $RPM_BUILD_ROOT/usr/local/bin",
                f"cp -a . $RPM_BUILD_ROOT/opt/{pkg_name}/",
                f"chmod +x $RPM_BUILD_ROOT/opt/{pkg_name}/{main_exe} 2>/dev/null || true",
                f"cat > $RPM_BUILD_ROOT/usr/local/bin/{pkg_name} << 'LAUNCHER_EOF'",
                launcher_body.rstrip("\n"),
                "LAUNCHER_EOF",
                f"chmod +x $RPM_BUILD_ROOT/usr/local/bin/{pkg_name}",
            ]
        )

        if create_desktop:
            desktop_body = render_desktop_entry(
                display_name=display_name,
                exec_command=f"/usr/local/bin/{pkg_name}",
                working_dir=f"/opt/{pkg_name}",
                icon_name=pkg_name,
                comment=description,
                categories=rpm_options.get("categories", "Utility;"),
                terminal=bool(rpm_options.get("terminal", False)),
            )
            lines.extend(
                [
                    "mkdir -p $RPM_BUILD_ROOT/usr/share/applications",
                    f"cat > $RPM_BUILD_ROOT/usr/share/applications/{pkg_name}.desktop << 'DESKTOP_EOF'",
                    desktop_body.rstrip("\n"),
                    "DESKTOP_EOF",
                ]
            )

        if has_icon:
            lines.extend(
                [
                    "mkdir -p $RPM_BUILD_ROOT/usr/share/pixmaps",
                    f"cp %{{SOURCE1}} $RPM_BUILD_ROOT/usr/share/pixmaps/{pkg_name}{icon_ext}",
                ]
            )

        lines.extend(
            [
                "",
                "%files",
                "%defattr(-,root,root,-)",
                f"/opt/{pkg_name}/*",
                f"/usr/local/bin/{pkg_name}",
            ]
        )
        if create_desktop:
            lines.append(f"/usr/share/applications/{pkg_name}.desktop")
        if has_icon:
            lines.append(f"/usr/share/pixmaps/{pkg_name}{icon_ext}")

        for phase in ("pre", "post", "preun", "postun"):
            script_body = rpm_options.get(f"{phase}_script")
            if script_body:
                lines.extend(["", f"%{phase}", script_body])

        packager_id = (
            rpm_options.get("packager")
            or self.config.get("publisher")
            or "Unknown <unknown@example.com>"
        )
        lines.extend(
            [
                "",
                "%changelog",
                f"* {_rpm_changelog_date()} {packager_id} - {version}-{release}",
                "- Package built by UnifyPy",
            ]
        )

        spec_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _build_rpm_package(
        self, rpmbuild_dir: Path, spec_file: Path, output_path: Path
    ) -> bool:
        self.ensure_output_dir(output_path)
        env = os.environ.copy()
        env["HOME"] = str(rpmbuild_dir.parent)

        command = [
            "rpmbuild",
            "--define",
            f"_topdir {rpmbuild_dir}",
            "-bb",
            str(spec_file),
        ]
        ok = self.runner.run_command(
            command,
            self.stage_name,
            "构建 RPM 安装包",
            80,
            shell=False,
            env=env,
        )
        if not ok:
            return False

        rpm_files = list((rpmbuild_dir / "RPMS").rglob("*.rpm"))
        if not rpm_files:
            if self.progress:
                self.progress.on_error(
                    RuntimeError("rpmbuild 执行完成但未找到生成的 .rpm 文件"),
                    self.stage_name,
                )
            return False

        shutil.copy2(rpm_files[0], output_path)
        return True

    def validate_config(self, format_type: str) -> List[str]:
        errors: List[str] = []
        rpm_options = self.get_format_config("rpm")

        if not self._resolve_summary(rpm_options):
            errors.append("RPM 配置缺少摘要字段: summary（或顶层 description / display_name）")
        if not self._resolve_license(rpm_options):
            errors.append("RPM 配置缺少许可证字段: license（可在顶层或 rpm 节点指定）")

        icon_path = self._resolve_icon(rpm_options)
        if icon_path and not os.path.exists(icon_path):
            errors.append(f"图标文件不存在: {icon_path}")

        if shutil.which("rpmbuild") is None:
            errors.append("rpmbuild 未安装，请安装 rpm-build（或 Debian/Ubuntu 下的 rpm）")

        return errors
