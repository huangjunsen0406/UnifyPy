#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin dynamically loading user-declared external plugins."""

import importlib
from typing import Optional

from unifypy.core.event_bus import EventBus
from unifypy.core.events import LOAD_CONFIG
from unifypy.core.plugin import BasePlugin


class ExternalPluginsLoaderPlugin(BasePlugin):
    name = "external_plugins_loader"
    priority = 22  # Runs right after ConfigPlugin (20)

    def __init__(self, context):
        super().__init__(context)
        self._bus: Optional[EventBus] = None

    def register(self, bus: EventBus) -> None:
        self._bus = bus
        bus.subscribe(LOAD_CONFIG, self.load_external_plugins, priority=self.priority)

    def load_external_plugins(self, ctx) -> None:
        if not ctx.config or self._bus is None:
            return
        plugin_specs = ctx.config.merged_config.get("plugins") or []
        if not isinstance(plugin_specs, list):
            return

        for spec in plugin_specs:
            self._load_single_plugin(ctx, str(spec))

    def _load_single_plugin(self, ctx, plugin_spec: str) -> None:
        if ":" not in plugin_spec:
            if ctx.progress:
                ctx.progress.warning(f"外部插件格式无效 (应为 module:Class): {plugin_spec}")
            return

        module_name, class_name = plugin_spec.split(":", 1)
        try:
            module = importlib.import_module(module_name)
            plugin_cls = getattr(module, class_name)
            instance = plugin_cls(ctx)
            if hasattr(instance, "register"):
                instance.register(self._bus)
                if ctx.progress:
                    ctx.progress.info(f"外部插件已加载: {plugin_spec}")
        except Exception as exc:
            if ctx.progress:
                ctx.progress.warning(f"加载外部插件失败 {plugin_spec}: {exc}")
