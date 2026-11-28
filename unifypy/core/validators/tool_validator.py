#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Platform packaging tool availability checker and auto-install coordinator."""

from typing import Any, Dict, List, Optional

from unifypy.core import logutil


class ToolValidator:
    """Verify required OS packaging tools exist (or auto-install when allowed)."""

    def __init__(self, tool_manager, progress_manager=None):
        self.tool_manager = tool_manager
        self.progress = progress_manager

    def check_platform_tools(
        self,
        platform: str,
        verbose: bool = False,
        format_type: Optional[str] = None,
        config: Optional[dict] = None,
    ) -> List[Dict[str, Any]]:
        required_tools = self.tool_manager.get_required_tools_for_platform(
            platform, format_type
        )
        missing_tools: List[Dict[str, Any]] = []

        for tool_info in required_tools:
            tool_name = tool_info["name"]
            display_name = tool_info["display_name"]
            resolved_path = self.tool_manager.resolve_tool_path(tool_name, config)

            if resolved_path:
                if self.progress and verbose:
                    self.progress.info(f"打包工具: {display_name} ({resolved_path})")
            else:
                missing_tools.append(tool_info)
                if self.progress and verbose:
                    self.progress.warning(f"未找到打包工具: {display_name}")

        return missing_tools

    def validate_and_raise(
        self,
        platform: str,
        verbose: bool = False,
        format_type: Optional[str] = None,
        config: Optional[dict] = None,
        allow_auto_install: bool = True,
    ) -> None:
        missing_tools = self.check_platform_tools(
            platform, verbose, format_type, config
        )
        if not missing_tools:
            return

        still_missing: List[Dict[str, Any]] = []
        can_auto_install = bool(
            allow_auto_install or getattr(self.tool_manager, "allow_auto_install", True)
        )

        if can_auto_install:
            self.tool_manager.allow_auto_install = True
            for tool_info in missing_tools:
                if not self._attempt_auto_install(tool_info):
                    still_missing.append(tool_info)
        else:
            still_missing = list(missing_tools)

        if still_missing:
            self._display_missing_tools_error(
                still_missing, allow_auto_install=bool(allow_auto_install)
            )
            raise RuntimeError("请安装缺失的打包工具后重试")

    def _attempt_auto_install(self, tool_info: Dict[str, Any]) -> bool:
        tool_name = tool_info["name"]
        display_name = tool_info["display_name"]

        # Inno Setup is never downloaded and executed silently.
        if tool_name == "inno-setup":
            return False

        if self.progress:
            self.progress.info(f"正在自动安装 {display_name}...")

        try:
            installed = self.tool_manager.auto_install_tool(tool_name)
        except Exception as exc:
            if self.progress:
                self.progress.warning(f"{display_name} 自动安装失败: {exc}")
            return False

        if installed and self.progress:
            self.progress.info(f"{display_name} 安装成功")
        return bool(installed)

    @staticmethod
    def _display_missing_tools_error(
        missing_tools: List[Dict[str, Any]],
        allow_auto_install: bool = True,
    ) -> None:
        auto_installable = {"appimagetool", "dpkg-deb", "rpmbuild"}

        logutil.error("缺少必要的打包工具:")
        for tool_info in missing_tools:
            logutil.error(f"  [{tool_info['display_name']}] {tool_info['description']}")
            logutil.info(f"    下载地址: {tool_info['download_url']}")

            for instruction in tool_info.get("install_instructions", ()):
                logutil.info(f"    {instruction}")

            if "config_example" in tool_info:
                logutil.info(f"    配置示例: {tool_info['config_example']}")

            if tool_info.get("name") in auto_installable and not allow_auto_install:
                logutil.info(
                    "    提示: 去掉 --no-allow-auto-install 可尝试自动安装（appimagetool 强制校验 SHA256）"
                )
            if tool_info.get("name") == "inno-setup":
                logutil.info("    注意: Inno Setup 出于安全考虑不自动静默安装，请手动安装。")
