#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin initializing ProgressManager and bridging library logs."""

from typing import Optional

from unifypy.core import logutil
from unifypy.core.event_bus import EventBus
from unifypy.core.events import ON_ERROR, ON_EXIT, ON_START
from unifypy.core.plugin import BasePlugin
from unifypy.utils.progress import ProgressManager


class ProgressPlugin(BasePlugin):
    name = "progress"
    priority = 10

    def __init__(self, context):
        super().__init__(context)
        self._log_handler: Optional[logutil.ProgressLogHandler] = None

    def register(self, bus: EventBus) -> None:
        bus.subscribe(ON_START, self.on_start, priority=self.priority)
        bus.subscribe(ON_ERROR, self.on_error, priority=5)
        bus.subscribe(ON_EXIT, self.on_exit, priority=999)

    def on_start(self, ctx) -> None:
        quiet = bool(getattr(ctx.args, "quiet", False))
        verbose = bool(getattr(ctx.args, "verbose", False)) and not quiet
        ctx.progress = ProgressManager(verbose=verbose, quiet=quiet)
        ctx.progress.start()

        self._log_handler = logutil.ProgressLogHandler(ctx.progress)
        logutil.logger.addHandler(self._log_handler)

    def on_error(self, ctx) -> None:
        if not ctx.progress:
            return
        for event, err in ctx.errors:
            ctx.progress.on_error(err, str(event))

    def on_exit(self, ctx) -> None:
        if self._log_handler is not None:
            logutil.logger.removeHandler(self._log_handler)
            self._log_handler = None
        if ctx.progress:
            ctx.progress.stop()
