#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Ensure ChineseSimplified.isl is present in Inno Setup's Languages folder on Windows."""

import shutil
from pathlib import Path
from typing import Optional

from unifypy.core.event_bus import EventBus
from unifypy.core.events import ENVIRONMENT_CHECK
from unifypy.core.plugin import BasePlugin
from unifypy.utils.paths import TEMPLATES_DIR


def find_project_chinese_isl(
    project_dir: Path, config_path: Optional[str] = None
) -> Optional[Path]:
    """Return a project-supplied ``ChineseSimplified.isl`` if one exists."""
    candidates = [project_dir / "ChineseSimplified.isl"]
    if config_path:
        candidates.insert(0, Path(config_path).resolve().parent / "ChineseSimplified.isl")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


class WindowsLanguagePlugin(BasePlugin):
    name = "windows_language"
    priority = 32  # Runs inside ENVIRONMENT_CHECK (30..39)

    def register(self, bus: EventBus) -> None:
        bus.subscribe(
            ENVIRONMENT_CHECK, self.ensure_chinese_language, priority=self.priority
        )

    def ensure_chinese_language(self, ctx) -> None:
        if ctx.config.current_platform != "windows" or getattr(
            ctx.args, "skip_installer", False
        ):
            return

        inno_options = ctx.config.get_platform_config("windows").get("inno_setup") or {}
        languages = inno_options.get("languages") or []
        if not any(lang in ("chinesesimplified", "chinese") for lang in languages):
            return

        if not ctx.tool_manager:
            return

        iscc_path = ctx.tool_manager.resolve_tool_path(
            "inno-setup", ctx.config.merged_config
        )
        if not iscc_path:
            return

        target_isl = Path(iscc_path).parent / "Languages" / "ChineseSimplified.isl"
        if target_isl.exists():
            return

        source_isl = find_project_chinese_isl(
            ctx.project_dir, getattr(ctx.config, "config_path", None)
        )
        bundled_template = TEMPLATES_DIR / "ChineseSimplified.isl.template"

        try:
            target_isl.parent.mkdir(parents=True, exist_ok=True)
            if source_isl is not None:
                shutil.copy2(source_isl, target_isl)
            elif bundled_template.is_file():
                content = bundled_template.read_text(encoding="utf-8")
                target_isl.write_text(content, encoding="utf-8-sig")
            else:
                return

            if ctx.progress:
                ctx.progress.info(f"已准备 Inno Setup 中文语言文件: {target_isl}")
        except OSError as exc:
            if ctx.progress:
                ctx.progress.warning(f"写入 Inno Setup 中文语言文件失败 ({exc})，将使用已有配置")
