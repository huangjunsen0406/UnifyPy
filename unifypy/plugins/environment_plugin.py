#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin validating host architecture, entry file, PyInstaller, and tools."""

from unifypy.core.event_bus import EventBus
from unifypy.core.events import ENVIRONMENT_CHECK
from unifypy.core.formats import resolve_requested_formats
from unifypy.core.platforms import is_supported_arch, normalize_arch
from unifypy.core.plugin import BasePlugin
from unifypy.core.validators.tool_validator import ToolValidator
from unifypy.utils.command_runner import SilentRunner
from unifypy.utils.tool_manager import ToolManager

STAGE_NAME = "环境检查"


class EnvironmentPlugin(BasePlugin):
    name = "environment"
    priority = 30

    def register(self, bus: EventBus) -> None:
        bus.subscribe(ENVIRONMENT_CHECK, self.environment_check, priority=self.priority)
        # Complete stage after all ENVIRONMENT_CHECK plugins (e.g. WindowsLanguagePlugin @ 32) run.
        bus.subscribe(ENVIRONMENT_CHECK, self.finish_stage, priority=39)

    def environment_check(self, ctx) -> None:
        if ctx.progress:
            ctx.progress.start_stage(STAGE_NAME, "验证项目配置和依赖")

        if not ctx.project_dir.exists():
            raise FileNotFoundError(f"项目目录不存在: {ctx.project_dir}")

        entry_file = ctx.config.resolve_path(ctx.config.get("entry"))
        if not entry_file.exists():
            raise FileNotFoundError(f"入口文件不存在: {entry_file}")
        if ctx.progress:
            ctx.progress.update_stage(STAGE_NAME, 20, f"入口文件: {entry_file}", absolute=True)

        try:
            arch = normalize_arch()
            if not is_supported_arch(arch):
                raise ValueError(f"不支持的架构: {arch}（仅支持 x64/arm64）")
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc

        allow_auto_install = bool(getattr(ctx.args, "allow_auto_install", True))
        if ctx.tool_manager is None:
            ctx.tool_manager = ToolManager(
                allow_auto_install=allow_auto_install,
                project_dir=str(ctx.project_dir),
                cache_manager=ctx.cache_manager,
            )
        else:
            ctx.tool_manager.allow_auto_install = allow_auto_install

        ctx.runner = ctx.runner or SilentRunner(ctx.progress)
        if not ctx.runner.check_tool_available("pyinstaller"):
            raise RuntimeError("PyInstaller 未安装，请运行: pip install pyinstaller")

        if not getattr(ctx.args, "skip_installer", False):
            validator = ToolValidator(
                tool_manager=ctx.tool_manager, progress_manager=ctx.progress
            )
            for fmt in self._resolve_formats(ctx):
                validator.validate_and_raise(
                    platform=ctx.config.current_platform,
                    verbose=bool(getattr(ctx.args, "verbose", False)),
                    format_type=fmt,
                    config=ctx.config.merged_config,
                    allow_auto_install=allow_auto_install,
                )

        if ctx.file_ops and not ctx.file_ops.check_disk_space(str(ctx.project_dir), 500):
            if ctx.progress:
                ctx.progress.warning("磁盘剩余空间不足 500MB，打包可能受影响")

    def finish_stage(self, ctx) -> None:
        if ctx.progress:
            ctx.progress.complete_stage(STAGE_NAME)

    @staticmethod
    def _resolve_formats(ctx) -> list:
        platform = ctx.config.current_platform
        platform_config = ctx.config.get_platform_config(platform)
        is_supported = (
            ctx.packager_registry.is_format_supported
            if ctx.packager_registry
            else None
        )
        return resolve_requested_formats(
            platform,
            cli_format=getattr(ctx.args, "format", None),
            platform_config=platform_config,
            is_format_supported=is_supported,
        )
