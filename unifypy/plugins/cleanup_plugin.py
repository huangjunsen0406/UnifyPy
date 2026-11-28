#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin cleaning up temporary build directory on exit."""

from unifypy.core.event_bus import EventBus
from unifypy.core.events import ON_EXIT
from unifypy.core.plugin import BasePlugin


class CleanupPlugin(BasePlugin):
    name = "cleanup"
    priority = 995

    def register(self, bus: EventBus) -> None:
        bus.subscribe(ON_EXIT, self.on_exit, priority=self.priority)

    def on_exit(self, ctx) -> None:
        if ctx.temp_dir and ctx.file_ops:
            ctx.file_ops.cleanup_temp_dir(str(ctx.temp_dir))
