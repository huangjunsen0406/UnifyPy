#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin handling --list-rollback and --rollback CLI commands."""

import datetime

from unifypy.core.event_bus import EventBus
from unifypy.core.events import HANDLE_ROLLBACK_COMMANDS
from unifypy.core.plugin import BasePlugin
from unifypy.utils.rollback import RollbackManager


class RollbackPlugin(BasePlugin):
    name = "rollback"
    priority = 15

    def register(self, bus: EventBus) -> None:
        bus.subscribe(
            HANDLE_ROLLBACK_COMMANDS, self.handle_commands, priority=self.priority
        )

    def handle_commands(self, ctx) -> None:
        if getattr(ctx.args, "list_rollback", False):
            self._list_sessions(ctx)
            return

        session_id = getattr(ctx.args, "rollback", None)
        if session_id:
            self._run_rollback(ctx, session_id)

    @staticmethod
    def _list_sessions(ctx) -> None:
        rb = RollbackManager(ctx.project_dir, ctx.progress)
        sessions = rb.list_rollback_sessions()
        if not sessions:
            print("没有可用的回滚会话")
            ctx.exit_code = 0
            ctx.should_exit = True
            return

        print("可用的回滚会话:")
        for session_id in sessions:
            info = rb.get_session_info(session_id)
            if not info:
                continue
            started = (
                datetime.datetime.fromtimestamp(info["start_time"]).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                if info.get("start_time")
                else "-"
            )
            print(f"  {session_id}  ({started}, 操作数: {info.get('operation_count', 0)})")
            print(f"    回滚命令: unifypy . --rollback {session_id}")

        ctx.exit_code = 0
        ctx.should_exit = True

    @staticmethod
    def _run_rollback(ctx, session_id: str) -> None:
        rb = RollbackManager(ctx.project_dir, ctx.progress)
        if not rb.load_operations(session_id):
            print(f"错误: 回滚会话不存在或无法读取: {session_id}")
            ctx.exit_code = 1
            ctx.should_exit = True
            return

        if rb.rollback():
            rb.cleanup()
            print(f"已完成会话回滚: {session_id}")
            ctx.exit_code = 0
        else:
            print(f"回滚会话部分失败: {session_id}")
            ctx.exit_code = 1
        ctx.should_exit = True
