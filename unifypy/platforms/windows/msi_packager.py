#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Windows MSI packager backed by WiX Toolset (candle + light)."""

import shutil
import tempfile
import uuid
from pathlib import Path
from typing import List, Optional
from xml.sax.saxutils import escape as xml_escape

from ..base import BasePackager


def _wix_tools_available() -> bool:
    return shutil.which("candle") is not None and shutil.which("light") is not None


def _escape_attr(value: str) -> str:
    return xml_escape(value, {'"': "&quot;", "'": "&apos;"})


def build_minimal_wxs(
    product_name: str,
    version: str,
    manufacturer: str,
    upgrade_code: str,
    component_guid: str,
    source_file: Path,
    install_name: str,
) -> str:
    """Generate a minimal WiX 3.x ``.wxs`` manifest for a single executable."""
    prod_attr = _escape_attr(product_name)
    mfg_attr = _escape_attr(manufacturer)
    ver_attr = _escape_attr(version)
    src_attr = _escape_attr(str(source_file.resolve()))
    exe_attr = _escape_attr(install_name)

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product Id="*"
           Name="{prod_attr}"
           Language="1033"
           Version="{ver_attr}"
           Manufacturer="{mfg_attr}"
           UpgradeCode="{upgrade_code}">
    <Package InstallerVersion="200" Compressed="yes" InstallScope="perMachine" />
    <MajorUpgrade DowngradeErrorMessage="A newer version is already installed." />
    <MediaTemplate EmbedCab="yes" />
    <Feature Id="ProductFeature" Title="{prod_attr}" Level="1">
      <ComponentGroupRef Id="ProductComponents" />
    </Feature>
  </Product>
  <Fragment>
    <Directory Id="TARGETDIR" Name="SourceDir">
      <Directory Id="ProgramFilesFolder">
        <Directory Id="INSTALLFOLDER" Name="{prod_attr}" />
      </Directory>
    </Directory>
  </Fragment>
  <Fragment>
    <ComponentGroup Id="ProductComponents" Directory="INSTALLFOLDER">
      <Component Id="MainExecutable" Guid="{component_guid}">
        <File Id="MainExe"
              Source="{src_attr}"
              Name="{exe_attr}"
              KeyPath="yes" />
      </Component>
    </ComponentGroup>
  </Fragment>
</Wix>
'''


class MSIPackager(BasePackager):
    """Build Windows ``.msi`` installers via WiX ``candle`` and ``light``."""

    def get_supported_formats(self) -> List[str]:
        return ["msi"]

    def validate_config(self, format_type: str) -> List[str]:
        errors: List[str] = []
        if not _wix_tools_available():
            errors.append(
                "未找到 WiX Toolset（需要 PATH 中的 candle 与 light）。"
                "可通过 `choco install wixtoolset` 或 https://wixtoolset.org/ 安装。"
            )
        if not self.config.get("name"):
            errors.append("缺少应用名称 name")
        if not self.config.get("version"):
            errors.append("缺少版本号 version")
        return errors

    def _resolve_main_exe(self, source_path: Path) -> Optional[Path]:
        if source_path.is_file():
            return source_path
        if not source_path.is_dir():
            return None

        app_name = self.config.get("name", "MyApp")
        for candidate in (source_path / f"{app_name}.exe", source_path / app_name):
            if candidate.is_file():
                return candidate

        for exe_file in sorted(source_path.glob("*.exe")):
            if exe_file.is_file():
                return exe_file
        return None

    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        if not self.can_package_format(format_type):
            if self.progress:
                self.progress.on_error(
                    ValueError(f"不支持的格式: {format_type}"), self.stage_name
                )
            return False

        if not _wix_tools_available():
            if self.progress:
                self.progress.on_error(
                    RuntimeError("未找到 WiX Toolset (candle/light)，请将其加入 PATH"),
                    self.stage_name,
                )
            return False

        main_exe = self._resolve_main_exe(source_path)
        if main_exe is None:
            if self.progress:
                self.progress.on_error(
                    RuntimeError(f"无法定位主可执行文件: {source_path}"),
                    self.stage_name,
                )
            return False

        msi_options = self.get_format_config("msi")
        product_name = (
            msi_options.get("product_name")
            or self.config.get("display_name")
            or self.config.get("name", "MyApp")
        )
        version = msi_options.get("version") or self.config.get("version", "1.0.0")
        manufacturer = (
            msi_options.get("manufacturer")
            or msi_options.get("publisher")
            or self.config.get("publisher", "Unknown")
        )

        upgrade_code = msi_options.get("upgrade_code") or str(
            uuid.uuid5(uuid.NAMESPACE_DNS, f"unifypy.msi.{product_name}")
        )
        component_guid = msi_options.get("component_guid") or str(uuid.uuid4())

        wxs_content = build_minimal_wxs(
            product_name=product_name,
            version=version,
            manufacturer=manufacturer,
            upgrade_code=upgrade_code,
            component_guid=component_guid,
            source_file=main_exe,
            install_name=main_exe.name,
        )

        self.ensure_output_dir(output_path)
        candle = shutil.which("candle")
        light = shutil.which("light")
        assert candle and light

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            wxs_path = temp_path / "product.wxs"
            wixobj_path = temp_path / "product.wixobj"
            wxs_path.write_text(wxs_content, encoding="utf-8")

            if not self.runner.run_command(
                [candle, "-nologo", "-out", str(wixobj_path), str(wxs_path)],
                self.stage_name,
                "WiX candle 编译",
                40,
                shell=False,
            ):
                return False

            if not self.runner.run_command(
                [light, "-nologo", "-out", str(output_path), str(wixobj_path)],
                self.stage_name,
                "WiX light 链接",
                40,
                shell=False,
            ):
                return False

        if output_path.exists():
            return True
        if self.progress:
            self.progress.on_error(
                RuntimeError(f"MSI 输出文件不存在: {output_path}"), self.stage_name
            )
        return False
