#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin loading configuration and initializing shared context services."""

from pathlib import Path
from typing import Optional

from unifypy.core.config import ConfigManager
from unifypy.core.context import BuildContext
from unifypy.core.environment import EnvironmentManager
from unifypy.core.event_bus import EventBus
from unifypy.core.events import LOAD_CONFIG
from unifypy.core.plugin import BasePlugin
from unifypy.platforms.registry import PackagerRegistry
from unifypy.utils.cache_manager import CacheManager
from unifypy.utils.file_ops import FileOperations
from unifypy.utils.paths import resolve_against_project


class ConfigPlugin(BasePlugin):
    name = "config"
    priority = 20

    def register(self, bus: EventBus) -> None:
        bus.subscribe(LOAD_CONFIG, self.load_config, priority=self.priority)

    def load_config(self, ctx: BuildContext) -> None:
        ctx.file_ops = ctx.file_ops or FileOperations()
        ctx.packager_registry = ctx.packager_registry or PackagerRegistry()
        ctx.env_manager = ctx.env_manager or EnvironmentManager(str(ctx.project_dir))
        ctx.cache_manager = ctx.cache_manager or CacheManager(str(ctx.project_dir))

        config_path = self._resolve_config_path(
            getattr(ctx.args, "config", None), ctx.project_dir
        )
        ctx.config = ConfigManager(config_path=config_path, args=vars(ctx.args))

    @staticmethod
    def _resolve_config_path(
        config_path: Optional[str], project_dir: Path
    ) -> Optional[str]:
        """Resolve --config relative to *project_dir* when not already absolute."""
        if not config_path:
            return None
        return str(resolve_against_project(config_path, Path(project_dir)).resolve())
