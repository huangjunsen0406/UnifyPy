#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin preparing output directories, --clean state, and valid icons."""

from pathlib import Path

from unifypy.core.event_bus import EventBus
from unifypy.core.events import PREPARE
from unifypy.core.plugin import BasePlugin
from unifypy.utils.file_ops import FileOperations

STAGE_NAME = "环境准备"


class PreparePlugin(BasePlugin):
    name = "prepare"
    priority = 40

    def register(self, bus: EventBus) -> None:
        bus.subscribe(PREPARE, self.prepare, priority=self.priority)

    def prepare(self, ctx) -> None:
        if ctx.progress:
            ctx.progress.start_stage(STAGE_NAME, "准备输出与构建目录")

        ctx.file_ops = ctx.file_ops or FileOperations()
        ctx.temp_dir = Path(ctx.file_ops.create_temp_dir("unifypy_build_"))

        if getattr(ctx.args, "clean", False):
            if ctx.progress:
                ctx.progress.update_stage(
                    STAGE_NAME, 50, "清理旧产物目录: dist/, installer/", absolute=True
                )
            ctx.file_ops.remove_dir(str(ctx.dist_dir))
            ctx.file_ops.remove_dir(str(ctx.installer_dir))

        ctx.file_ops.ensure_dir(str(ctx.dist_dir))
        ctx.file_ops.ensure_dir(str(ctx.installer_dir))

        # Strip non-existent icon paths so PyInstaller does not abort on optional missing icons.
        icon_path = ctx.config.get("icon")
        if icon_path and not ctx.config.resolve_path(icon_path).exists():
            ctx.config.merged_config.pop("icon", None)
            py_section = ctx.config.merged_config.get("pyinstaller")
            if isinstance(py_section, dict):
                py_section.pop("icon", None)

        if ctx.progress:
            ctx.progress.complete_stage(STAGE_NAME)
