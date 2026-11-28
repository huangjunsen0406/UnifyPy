#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle build engine driving plugins via EventBus."""

from .context import BuildContext
from .event_bus import EventBus
from .events import (
    BUILD_EXECUTABLE,
    ENVIRONMENT_CHECK,
    GENERATE_INSTALLERS,
    HANDLE_ROLLBACK_COMMANDS,
    LOAD_CONFIG,
    ON_ERROR,
    ON_EXIT,
    ON_START,
    ON_SUCCESS,
    PREPARE,
)

_PIPELINE_EVENTS = (
    LOAD_CONFIG,
    ENVIRONMENT_CHECK,
    PREPARE,
    BUILD_EXECUTABLE,
    GENERATE_INSTALLERS,
)


class Engine:
    """Coordinate ordered lifecycle events, rollback hooks, and process exit code."""

    def __init__(self, context: BuildContext, plugin_manager):
        self.context = context
        self.plugin_manager = plugin_manager
        self.bus = EventBus()

    def setup(self) -> None:
        plugins = self.plugin_manager.load_builtin_plugins()
        self.plugin_manager.register_plugins(self.bus, plugins)

    def _emit_checked(self, event: str) -> None:
        self.bus.emit(event, self.context)
        if self.context.errors:
            raise self.context.errors[-1][1]

    def _safe_emit(self, event: str) -> None:
        try:
            self.bus.emit(event, self.context)
        except Exception:
            pass

    def run(self) -> int:
        ctx = self.context
        try:
            self._emit_checked(ON_START)

            self.bus.emit(HANDLE_ROLLBACK_COMMANDS, ctx)
            if ctx.should_exit:
                self._safe_emit(ON_EXIT)
                return ctx.exit_code

            for event in _PIPELINE_EVENTS:
                self._emit_checked(event)

            self.bus.emit(ON_SUCCESS, ctx)
            self._safe_emit(ON_EXIT)
            return 0

        except KeyboardInterrupt:
            interrupt_err = RuntimeError("用户中断构建")
            ctx.errors.append(("interrupt", interrupt_err))
            if ctx.progress:
                ctx.progress.on_error(interrupt_err, "构建中断")
            self._safe_emit(ON_ERROR)
            self._safe_emit(ON_EXIT)
            return 1

        except Exception as exc:
            if not ctx.errors or ctx.errors[-1][1] is not exc:
                ctx.errors.append(("engine", exc))
            self._safe_emit(ON_ERROR)
            self._safe_emit(ON_EXIT)
            return 1
