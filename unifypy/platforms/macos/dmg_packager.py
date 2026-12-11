#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS DMG disk-image installer packager using bundled create-dmg."""

import os
from pathlib import Path
from typing import Any, Dict, List

from unifypy.utils.macos_codesign import MacOSCodeSigner, resolve_codesign_identity

from ..base import BasePackager


class DMGPackager(BasePackager):
    """Build macOS ``.dmg`` disk images from ``.app`` bundles."""

    def get_supported_formats(self) -> List[str]:
        return ["dmg"]

    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        if not self.can_package_format(format_type):
            if self.progress:
                self.progress.on_error(
                    ValueError(f"不支持的格式: {format_type}"), self.stage_name
                )
            return False

        create_dmg_bin = self.tool_manager.ensure_tool("create-dmg")
        if not source_path.exists() or not source_path.is_dir() or not source_path.name.endswith(".app"):
            if self.progress:
                self.progress.on_error(
                    RuntimeError(f"无效的 macOS .app 产物路径: {source_path}"),
                    self.stage_name,
                )
            return False

        self.ensure_output_dir(output_path)
        # create-dmg refuses to overwrite an existing DMG file.
        if output_path.exists():
            output_path.unlink()

        dmg_options = self.get_format_config("dmg") or self.get_format_config(
            "create_dmg"
        )
        command = self._build_create_dmg_command(
            dmg_options, source_path, output_path, create_dmg_bin
        )

        ok = self.runner.run_command(
            command, self.stage_name, "创建 DMG 磁盘映像", 80, shell=False
        )
        if ok and output_path.exists():
            identity = resolve_codesign_identity(self.config)
            if identity:
                signer = MacOSCodeSigner(verbose=bool(dmg_options.get("verbose", False)))
                if not signer.check_codesign_available():
                    if self.progress:
                        self.progress.on_error(
                            RuntimeError(
                                f"codesign 不可用，无法使用开发者证书签名 DMG ({identity})"
                            ),
                            self.stage_name,
                        )
                    return False
                if not signer.sign_artifact(output_path, identity):
                    if self.progress:
                        self.progress.on_error(
                            RuntimeError(f"DMG 开发者证书签名失败 ({identity})"),
                            self.stage_name,
                        )
                    return False
                if self.progress:
                    self.progress.info(f"已使用开发者证书签名 DMG: {output_path.name}")
            return True

        if self.progress:
            self.progress.on_error(
                RuntimeError(f"DMG 文件生成失败: {output_path}"), self.stage_name
            )
        return False

    def _build_create_dmg_command(
        self,
        dmg_options: Dict[str, Any],
        app_path: Path,
        output_path: Path,
        create_dmg_bin: str,
    ) -> List[str]:
        default_label = self.config.get("display_name") or self.config.get(
            "name", "MyApp"
        )
        volname = dmg_options.get("volname") or f"{default_label} Installer"
        command = [create_dmg_bin, "--volname", str(volname)]

        window_size = dmg_options.get("window_size")
        if isinstance(window_size, list) and len(window_size) == 2:
            command.extend(["--window-size", str(window_size[0]), str(window_size[1])])

        window_pos = dmg_options.get("window_pos")
        if isinstance(window_pos, list) and len(window_pos) == 2:
            command.extend(["--window-pos", str(window_pos[0]), str(window_pos[1])])

        if "icon_size" in dmg_options:
            command.extend(["--icon-size", str(dmg_options["icon_size"])])

        for opt_key, flag in (
            ("background", "--background"),
            ("volicon", "--volicon"),
            ("eula", "--eula"),
        ):
            file_val = dmg_options.get(opt_key)
            if file_val and os.path.exists(file_val):
                command.extend([flag, str(file_val)])

        if dmg_options.get("app_drop_link", True):
            drop_x = dmg_options.get("app_drop_x", 448)
            drop_y = dmg_options.get("app_drop_y", 120)
            command.extend(["--app-drop-link", str(drop_x), str(drop_y)])

        icon_pos = dmg_options.get("icon_position")
        if isinstance(icon_pos, list) and len(icon_pos) == 2:
            command.extend(
                ["--icon", app_path.name, str(icon_pos[0]), str(icon_pos[1])]
            )

        command.extend(["--format", str(dmg_options.get("format", "UDZO"))])

        if dmg_options.get("filesystem"):
            command.extend(["--filesystem", str(dmg_options["filesystem"])])
        hide_ext = dmg_options.get("hide_extension")
        if hide_ext is True:
            command.extend(["--hide-extension", app_path.name])
        elif isinstance(hide_ext, str) and hide_ext.strip():
            command.extend(["--hide-extension", hide_ext.strip()])
        elif isinstance(hide_ext, list):
            for item in hide_ext:
                if isinstance(item, str) and item.strip():
                    command.extend(["--hide-extension", item.strip()])
        if dmg_options.get("verbose"):
            command.append("--hdiutil-verbose")

        command.extend([str(output_path), str(app_path)])
        return command

    def validate_config(self, format_type: str) -> List[str]:
        errors: List[str] = []
        dmg_options = self.get_format_config("dmg") or self.get_format_config(
            "create_dmg"
        )

        file_checks = (
            ("background", "DMG 背景图片不存在"),
            ("volicon", "DMG 卷图标不存在"),
            ("eula", "DMG 许可协议文件不存在"),
        )
        for key, label in file_checks:
            path_val = dmg_options.get(key)
            if path_val and not os.path.exists(path_val):
                errors.append(f"{label}: {path_val}")

        return errors
