#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Windows EXE installer packager backed by Inno Setup (ISCC.exe)."""

import os
import tempfile
from pathlib import Path
from typing import List, Optional

from unifypy.plugins.windows_language_plugin import find_project_chinese_isl
from unifypy.utils.paths import TEMPLATES_DIR
from unifypy.utils.tool_manager import ToolManager

from ..base import BasePackager
from .iss_builder import generate_iss_script, process_iss_template


class InnoSetupPackager(BasePackager):
    """Compile Windows Setup EXE installers via Inno Setup."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._project_chinese_isl: Optional[Path] = find_project_chinese_isl(
            self.project_dir, self.config_file_path
        )

    def get_supported_formats(self) -> List[str]:
        return ["exe"]

    def _resolve_compiler(self) -> Optional[str]:
        if self.tool_manager:
            return self.tool_manager.resolve_tool_path("inno-setup", self.config)
        configured = self.config.get("inno_setup_path")
        if configured and os.path.exists(configured):
            return configured
        return ToolManager._probe_inno_setup()

    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        if not self.can_package_format(format_type):
            if self.progress:
                self.progress.on_error(
                    ValueError(f"不支持的格式: {format_type}"), self.stage_name
                )
            return False

        compiler_path = self._resolve_compiler()
        if not compiler_path:
            if self.progress:
                self.progress.on_error(
                    RuntimeError("未找到 Inno Setup 编译器 (ISCC.exe)"),
                    self.stage_name,
                    "请从 https://jrsoftware.org/isdl.php 安装 Inno Setup，"
                    "或在 build.json 中设置 inno_setup_path。",
                )
            return False

        cache_mgr = self.get_cache_manager()
        app_id = cache_mgr.get_or_generate_app_id(self.config)
        inno_options = dict(self.get_format_config("inno_setup"))
        inno_options.setdefault("app_id", app_id)

        if self.progress:
            self.progress.info(f"Inno Setup AppId: {inno_options['app_id']}")

        iss_content = self._render_iss(inno_options, source_path, output_path)
        cache_mgr.save_config_hash(
            cache_mgr.calculate_config_hash(self.config, "windows"), "windows"
        )

        self.ensure_output_dir(output_path)

        # UTF-8 with BOM is required by Inno Setup to render non-ASCII strings properly.
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".iss", delete=False, encoding="utf-8-sig"
        ) as handle:
            handle.write(iss_content)
            iss_file = handle.name

        try:
            ok = self.runner.run_command(
                [compiler_path, "/Q", iss_file],
                self.stage_name,
                "编译 Inno Setup 安装程序",
                80,
                shell=False,
            )
            if not ok:
                return False
            if not output_path.exists():
                if self.progress:
                    self.progress.on_error(
                        RuntimeError(f"安装包未生成: {output_path}"), self.stage_name
                    )
                return False
            return True
        finally:
            try:
                os.unlink(iss_file)
            except OSError:
                pass

    def _render_iss(
        self, inno_options: dict, source_path: Path, output_path: Path
    ) -> str:
        isl_path = (
            str(self._project_chinese_isl.resolve()).replace("/", "\\")
            if self._project_chinese_isl
            else r"compiler:Languages\ChineseSimplified.isl"
        )
        template_file = TEMPLATES_DIR / "setup.iss.template"
        if template_file.is_file():
            return process_iss_template(
                template_path=template_file,
                app_config=self.config,
                format_config=inno_options,
                source_path=source_path,
                output_path=output_path,
                chinese_isl_path=isl_path,
            )
        return generate_iss_script(
            app_config=self.config,
            format_config=inno_options,
            source_path=source_path,
            output_path=output_path,
            project_chinese_file=(
                str(self._project_chinese_isl) if self._project_chinese_isl else None
            ),
        )

    def validate_config(self, format_type: str) -> List[str]:
        errors: List[str] = []
        inno_options = self.get_format_config("inno_setup")

        if not self._resolve_compiler():
            errors.append("未找到 Inno Setup 编译器 (ISCC.exe)")

        license_file = inno_options.get("license_file")
        if license_file and not os.path.exists(license_file):
            errors.append(f"许可证文件不存在: {license_file}")

        setup_icon = inno_options.get("setup_icon")
        if setup_icon and not os.path.exists(setup_icon):
            errors.append(f"安装程序图标不存在: {setup_icon}")

        return errors
