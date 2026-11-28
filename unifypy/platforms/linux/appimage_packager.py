#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Linux portable AppImage packager using appimagetool."""

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from ..base import BasePackager
from .common import (
    copy_application_payload,
    detect_main_executable,
    render_desktop_entry,
)


class AppImagePackager(BasePackager):
    """Build single-file portable ``.AppImage`` bundles."""

    def get_supported_formats(self) -> List[str]:
        return ["appimage"]

    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        if not self.can_package_format(format_type):
            if self.progress:
                self.progress.on_error(
                    ValueError(f"不支持的格式: {format_type}"), self.stage_name
                )
            return False

        appimage_options = self.get_format_config("appimage")
        global_name = self.config.get("name", "myapp")

        with tempfile.TemporaryDirectory() as temp_dir:
            app_dir = Path(temp_dir) / "AppDir"
            main_exe = detect_main_executable(source_path, global_name)
            copy_application_payload(
                source_path,
                app_dir,
                executable_name=main_exe if source_path.is_dir() else global_name,
                preserve_symlinks=True,
            )
            launched_bin = main_exe if source_path.is_dir() else global_name
            self._write_apprun(app_dir, launched_bin)
            self._write_desktop_file(app_dir, appimage_options)
            self._stage_icon(app_dir, appimage_options)

            return self._run_appimagetool(app_dir, output_path)

    @staticmethod
    def _write_apprun(app_dir: Path, executable_name: str) -> None:
        apprun_path = app_dir / "AppRun"
        apprun_content = (
            "#!/bin/bash\n"
            'SELF_DIR="$(cd "$(dirname "$0")" && pwd)"\n'
            'export LD_LIBRARY_PATH="$SELF_DIR/_internal:${LD_LIBRARY_PATH}"\n'
            'cd "$SELF_DIR" || exit 1\n'
            f'exec "$SELF_DIR/{executable_name}" "$@"\n'
        )
        apprun_path.write_text(apprun_content, encoding="utf-8")
        apprun_path.chmod(0o755)

    def _write_desktop_file(
        self, app_dir: Path, appimage_options: Dict[str, Any]
    ) -> None:
        app_id_name = appimage_options.get("name") or self.config.get("name", "myapp")
        display_name = self.config.get("display_name") or self.config.get(
            "name", app_id_name
        )
        comment = (
            appimage_options["comment"]
            if "comment" in appimage_options and appimage_options["comment"] is not None
            else (self.config.get("description") or display_name)
        )

        desktop_body = render_desktop_entry(
            display_name=display_name,
            exec_command=app_id_name,
            icon_name=app_id_name,
            comment=comment,
            categories=appimage_options.get("categories", "Utility;"),
            terminal=bool(appimage_options.get("terminal", False)),
            version=self.config.get("version", "1.0.0"),
            generic_name=appimage_options.get("generic_name"),
            keywords=appimage_options.get("keywords"),
        )
        desktop_file = app_dir / f"{app_id_name}.desktop"
        desktop_file.write_text(desktop_body, encoding="utf-8")
        desktop_file.chmod(0o755)

    def _stage_icon(self, app_dir: Path, appimage_options: Dict[str, Any]) -> None:
        app_id_name = appimage_options.get("name") or self.config.get("name", "myapp")
        icon_path = (
            appimage_options.get("icon")
            if "icon" in appimage_options
            else self.config.get("icon")
        )
        if icon_path and os.path.exists(icon_path):
            ext = Path(icon_path).suffix
            shutil.copy2(icon_path, app_dir / f"{app_id_name}{ext}")
        elif self.progress:
            self.progress.warning("未提供图标文件，AppImage 将不含应用图标")

    def _run_appimagetool(self, app_dir: Path, output_path: Path) -> bool:
        self.ensure_output_dir(output_path)
        env = os.environ.copy()
        env["ARCH"] = self.env_manager.get_arch_for_format("appimage")

        ok = self.runner.run_command(
            ["appimagetool", str(app_dir), str(output_path)],
            self.stage_name,
            "构建 AppImage 便携包",
            80,
            shell=False,
            env=env,
        )
        if ok and output_path.exists():
            output_path.chmod(0o755)
            return True
        if self.progress:
            self.progress.on_error(
                RuntimeError(f"AppImage 生成失败: {output_path}"), self.stage_name
            )
        return False

    def validate_config(self, format_type: str) -> List[str]:
        errors: List[str] = []
        if shutil.which("appimagetool") is None:
            errors.append(
                "appimagetool 未安装，请从 https://github.com/AppImage/appimagetool/releases 下载并放入 PATH"
            )
        if not self.config.get("name"):
            errors.append("AppImage 配置缺少应用名称 (name)")
        return errors
