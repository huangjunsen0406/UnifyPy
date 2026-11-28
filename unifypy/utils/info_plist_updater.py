#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS Info.plist permission updater using Python's standard plistlib."""

import plistlib
from pathlib import Path
from typing import Any, Dict

from unifypy.core import logutil
from unifypy.core.macos_permissions import CONFIG_TO_PLIST_MAPPING


class InfoPlistUpdater:
    """Inject configured NS*UsageDescription privacy keys into ``Contents/Info.plist``."""

    PERMISSION_MAPPING = CONFIG_TO_PLIST_MAPPING

    def __init__(self, verbose: bool = False):
        self.verbose: bool = verbose

    def update_app_info_plist(
        self, app_path: Path, macos_config: Dict[str, Any]
    ) -> bool:
        if not app_path.exists() or not app_path.name.endswith(".app"):
            logutil.error(f"无效的 .app 包路径: {app_path}")
            return False

        plist_path = app_path / "Contents" / "Info.plist"
        if not plist_path.is_file():
            logutil.error(f"Info.plist 不存在: {plist_path}")
            return False

        try:
            with open(plist_path, "rb") as handle:
                plist_data = plistlib.load(handle)
        except (OSError, plistlib.InvalidFileException) as exc:
            logutil.error(f"无法解析 Info.plist ({plist_path}): {exc}")
            return False

        updated_keys = 0
        for config_key, description in macos_config.items():
            plist_key = self.PERMISSION_MAPPING.get(config_key)
            if plist_key and description:
                plist_data[plist_key] = str(description)
                updated_keys += 1

        if macos_config.get("audio_usage_description") or macos_config.get(
            "microphone_usage_description"
        ):
            bg_modes = plist_data.get("UIBackgroundModes")
            if not isinstance(bg_modes, list):
                bg_modes = []
            if "audio" not in bg_modes:
                bg_modes.append("audio")
            plist_data["UIBackgroundModes"] = bg_modes

        if macos_config.get("audio_usage_description"):
            plist_data["AVAudioSessionCategoryPlayAndRecord"] = True

        try:
            with open(plist_path, "wb") as handle:
                plistlib.dump(plist_data, handle)
        except OSError as exc:
            logutil.error(f"写入 Info.plist 失败 ({plist_path}): {exc}")
            return False

        if self.verbose and updated_keys:
            logutil.info(f"已写入 {updated_keys} 项 macOS 隐私权限描述至 Info.plist")
        return True

    def list_app_permissions(self, app_path: Path) -> Dict[str, str]:
        plist_path = app_path / "Contents" / "Info.plist"
        if not plist_path.is_file():
            return {}
        try:
            with open(plist_path, "rb") as handle:
                plist_data = plistlib.load(handle)
        except (OSError, plistlib.InvalidFileException):
            return {}

        return {
            plist_key: str(plist_data[plist_key])
            for plist_key in self.PERMISSION_MAPPING.values()
            if plist_key in plist_data
        }
