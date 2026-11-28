#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin handling --dry-run flag."""

from unifypy.core.event_bus import EventBus
from unifypy.core.events import ON_START
from unifypy.core.plugin import BasePlugin


class DryRunPlugin(BasePlugin):
    name = "dry_run"
    priority = 12

    def register(self, bus: EventBus) -> None:
        bus.subscribe(ON_START, self.on_start, priority=self.priority)

    def on_start(self, ctx) -> None:
        if not getattr(ctx.args, "dry_run", False):
            return
        ctx.args.skip_exe = True
        ctx.args.skip_installer = True
        if ctx.progress:
            ctx.progress.info("Dry-run 模式：仅执行环境检查与准备，跳过构建与打包")
