#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Automatic filesystem rollback tracking around build preparation and execution."""

import shutil
from pathlib import Path
from typing import Iterable, Optional

from unifypy.core.event_bus import EventBus
from unifypy.core.events import ON_ERROR, ON_START, ON_SUCCESS, PREPARE
from unifypy.core.plugin import BasePlugin
from unifypy.utils.file_ops import FileOperations
from unifypy.utils.rollback import RollbackManager

_DEFAULT_IGNORED_NAMES = (
    "__pycache__",
    ".DS_Store",
    ".git",
    ".gitignore",
    "*.pyc",
    "*.pyo",
    "*.log",
)


class _RollbackFileOps(FileOperations):
    """Decorator around ``FileOperations`` recording reversible changes via ``RollbackManager``."""

    def __init__(
        self,
        base_ops: FileOperations,
        rollback_manager: RollbackManager,
        excluded_roots: Optional[Iterable[Path]] = None,
        ignore_patterns: Optional[Iterable[str]] = None,
    ):
        super().__init__()
        self._base = base_ops
        self._rollback = rollback_manager
        self._excluded_roots = [Path(p).resolve() for p in (excluded_roots or ())]
        self._ignore_patterns = tuple(ignore_patterns or _DEFAULT_IGNORED_NAMES)

    def _is_excluded(self, target: Path) -> bool:
        resolved = target.resolve()
        return any(
            resolved == root or root in resolved.parents
            for root in self._excluded_roots
        )

    def _is_ignored_file(self, target: Path) -> bool:
        name = target.name
        for pattern in self._ignore_patterns:
            if pattern == name or (
                pattern.startswith("*.") and name.endswith(pattern[1:])
            ):
                return True
        return False

    def ensure_dir(self, dir_path: str) -> None:
        target = Path(dir_path)
        if self._is_excluded(target) or target.exists():
            self._base.ensure_dir(dir_path)
            return
        self._rollback.safe_create_dir(target)

    def remove_dir(self, dir_path: str) -> None:
        target = Path(dir_path)
        if not target.exists():
            return
        if self._is_excluded(target):
            self._base.remove_dir(str(target))
            return
        self._backup_and_remove_tree(target)

    def _backup_and_remove_tree(self, directory: Path) -> None:
        for item in directory.iterdir():
            if item.is_file():
                if not self._is_ignored_file(item):
                    self._rollback.safe_delete_file(item)
            elif item.is_dir():
                self._backup_and_remove_tree(item)
        try:
            directory.rmdir()
        except OSError:
            pass

    def create_temp_dir(self, prefix: str = "unifypy_") -> str:
        temp_path = self._base.create_temp_dir(prefix)
        self._rollback.track_dir_creation(Path(temp_path))
        return temp_path


def _prune_old_sessions(rollback_manager: RollbackManager, keep_count: int) -> None:
    if keep_count <= 0:
        return
    stale_sessions = rollback_manager.list_rollback_sessions()[keep_count:]
    for session_id in stale_sessions:
        backup_dir = rollback_manager.rollback_dir / f"backup_{session_id}"
        log_file = rollback_manager.rollback_dir / f"operations_{session_id}.json"
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
        try:
            if log_file.exists():
                log_file.unlink()
        except OSError:
            continue


class AutoRollbackPlugin(BasePlugin):
    name = "auto_rollback"
    priority = 35  # Wraps file_ops right before PreparePlugin (40)

    def register(self, bus: EventBus) -> None:
        bus.subscribe(ON_START, self.on_start, priority=18)
        bus.subscribe(PREPARE, self.on_prepare, priority=self.priority)
        bus.subscribe(ON_ERROR, self.on_error, priority=4)
        bus.subscribe(ON_SUCCESS, self.on_success, priority=91)

    def on_start(self, ctx) -> None:
        if getattr(ctx.args, "no_rollback", False):
            ctx.state["rollback_enabled"] = False
            return

        rollback_manager = RollbackManager(ctx.project_dir, ctx.progress)
        ctx.state["rollback_enabled"] = True
        ctx.state["rollback_manager"] = rollback_manager

        keep_count = getattr(ctx.args, "rollback_keep", 3) or 0
        _prune_old_sessions(rollback_manager, keep_count)

    def on_prepare(self, ctx) -> None:
        if not ctx.state.get("rollback_enabled") or not ctx.file_ops:
            return
        rollback_manager = ctx.state.get("rollback_manager")
        if not rollback_manager:
            return

        excluded = (
            ctx.dist_dir,
            ctx.installer_dir,
            ctx.project_dir / ".unifypy",
            ctx.project_dir / ".unifypy_rollback",
            ctx.project_dir / "build",
        )
        ctx.file_ops = _RollbackFileOps(
            ctx.file_ops, rollback_manager, excluded_roots=excluded
        )

    def on_error(self, ctx) -> None:
        rollback_manager: Optional[RollbackManager] = ctx.state.get("rollback_manager")
        if not rollback_manager:
            return
        rollback_manager.rollback()
        rollback_manager.cleanup()

    def on_success(self, ctx) -> None:
        rollback_manager: Optional[RollbackManager] = ctx.state.get("rollback_manager")
        if rollback_manager:
            rollback_manager.cleanup()
