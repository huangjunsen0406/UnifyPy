#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""macOS entitlements.plist generator driven by privacy and runtime settings."""

import plistlib
from pathlib import Path
from typing import Any, Dict, List

from unifypy.core import logutil
from unifypy.core.macos_permissions import CONFIG_TO_PLIST_MAPPING

# Human-readable labels & categories for build summary reporting.
_PERMISSION_META = {
    "microphone_usage_description": ("设备权限", "麦克风访问"),
    "camera_usage_description": ("设备权限", "摄像头访问"),
    "screen_capture_usage_description": ("设备权限", "屏幕录制"),
    "speech_recognition_usage_description": ("设备权限", "语音识别"),
    "bluetooth_always_usage_description": ("设备权限", "蓝牙访问"),
    "bluetooth_peripheral_usage_description": ("设备权限", "蓝牙外设"),
    "local_network_usage_description": ("网络权限", "本地网络访问"),
    "contacts_usage_description": ("个人信息权限", "通讯录访问"),
    "calendars_usage_description": ("个人信息权限", "日历访问"),
    "calendars_write_only_access_usage_description": ("个人信息权限", "日历访问（仅写入）"),
    "calendars_full_access_usage_description": ("个人信息权限", "日历访问（完全）"),
    "reminders_usage_description": ("个人信息权限", "提醒事项访问"),
    "reminders_full_access_usage_description": ("个人信息权限", "提醒事项访问（完全）"),
    "location_usage_description": ("个人信息权限", "位置服务"),
    "location_when_in_use_usage_description": ("个人信息权限", "位置服务（使用时）"),
    "location_always_and_when_in_use_usage_description": ("个人信息权限", "位置服务（始终）"),
    "photo_library_usage_description": ("文件访问权限", "照片库访问"),
    "photo_library_add_usage_description": ("文件访问权限", "照片库写入"),
    "music_usage_description": ("文件访问权限", "音乐库访问"),
    "desktop_folder_usage_description": ("文件访问权限", "桌面文件夹访问"),
    "documents_folder_usage_description": ("文件访问权限", "文档文件夹访问"),
    "downloads_folder_usage_description": ("文件访问权限", "下载文件夹访问"),
    "network_volumes_usage_description": ("文件访问权限", "网络卷访问"),
    "removable_volumes_usage_description": ("文件访问权限", "可移动卷访问"),
    "apple_events_usage_description": ("系统权限", "AppleScript 控制"),
    "system_administration_usage_description": ("系统权限", "系统管理权限"),
    "accessibility_usage_description": ("系统权限", "辅助功能"),
}


class EntitlementsGenerator:
    """Build Apple XML ``entitlements.plist`` files from ``platforms.macos`` config."""

    CONFIG_TO_PLIST_MAPPING = CONFIG_TO_PLIST_MAPPING

    PRIVACY_TO_ENTITLEMENTS_MAPPING = {
        "NSMicrophoneUsageDescription": [
            "com.apple.security.device.audio-input",
            "com.apple.security.device.microphone",
        ],
        "NSCameraUsageDescription": ["com.apple.security.device.camera"],
        "NSScreenCaptureUsageDescription": ["com.apple.security.device.screen-capture"],
        "NSLocationWhenInUseUsageDescription": ["com.apple.security.personal-information.location"],
        "NSLocationAlwaysAndWhenInUseUsageDescription": ["com.apple.security.personal-information.location"],
        "NSLocationUsageDescription": ["com.apple.security.personal-information.location"],
        "NSContactsUsageDescription": ["com.apple.security.personal-information.addressbook"],
        "NSCalendarsUsageDescription": ["com.apple.security.personal-information.calendars"],
        "NSCalendarsWriteOnlyAccessUsageDescription": ["com.apple.security.personal-information.calendars"],
        "NSCalendarsFullAccessUsageDescription": ["com.apple.security.personal-information.calendars"],
        "NSRemindersUsageDescription": ["com.apple.security.personal-information.calendars"],
        "NSRemindersFullAccessUsageDescription": ["com.apple.security.personal-information.calendars"],
        "NSPhotoLibraryUsageDescription": ["com.apple.security.assets.pictures.read-write"],
        "NSPhotoLibraryAddUsageDescription": ["com.apple.security.assets.pictures.read-write"],
        "NSAppleMusicUsageDescription": ["com.apple.security.assets.music.read-only"],
        "NSSpeechRecognitionUsageDescription": ["com.apple.security.device.speech-recognition"],
        "NSBluetoothAlwaysUsageDescription": ["com.apple.security.device.bluetooth"],
        "NSBluetoothPeripheralUsageDescription": ["com.apple.security.device.bluetooth"],
        "NSLocalNetworkUsageDescription": [
            "com.apple.security.network.client",
            "com.apple.security.network.server",
        ],
        "NSAppleEventsUsageDescription": ["com.apple.security.automation.apple-events"],
        "NSDesktopFolderUsageDescription": ["com.apple.security.files.user-selected.read-write"],
        "NSDocumentsFolderUsageDescription": ["com.apple.security.files.user-selected.read-write"],
        "NSDownloadsFolderUsageDescription": ["com.apple.security.files.downloads.read-write"],
        "NSNetworkVolumesUsageDescription": ["com.apple.security.files.user-selected.read-write"],
        "NSRemovableVolumesUsageDescription": ["com.apple.security.files.user-selected.read-write"],
        "NSSystemAdministrationUsageDescription": [
            "com.apple.security.temporary-exception.files.absolute-path.read-write"
        ],
    }

    def __init__(self, progress_callback=None):
        self.progress_callback = progress_callback

    def generate_entitlements(
        self, macos_config: Dict[str, Any], development: bool = False
    ) -> str:
        """Build XML plist text for *macos_config*."""
        entitlements = self._extract_required_entitlements(macos_config)

        entitlements["com.apple.security.network.client"] = True
        if macos_config.get("local_network_usage_description"):
            entitlements["com.apple.security.network.server"] = True

        is_sandboxed = bool(macos_config.get("sandboxed", False))
        if is_sandboxed:
            entitlements["com.apple.security.app-sandbox"] = True
            self._add_sandbox_entitlements(entitlements, macos_config)
        else:
            entitlements["com.apple.security.app-sandbox"] = False

        self._add_runtime_entitlements(entitlements, macos_config, is_sandboxed)

        if development:
            self._add_development_entitlements(entitlements)

        self._add_special_entitlements(entitlements, macos_config)
        return plistlib.dumps(
            entitlements, fmt=plistlib.FMT_XML, sort_keys=True
        ).decode("utf-8")

    def _extract_required_entitlements(
        self, macos_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        entitlements: Dict[str, Any] = {}
        is_sandboxed = bool(macos_config.get("sandboxed", False))

        for config_key, description in macos_config.items():
            if not description or config_key not in self.CONFIG_TO_PLIST_MAPPING:
                continue
            plist_key = self.CONFIG_TO_PLIST_MAPPING[config_key]
            mapped_keys = self.PRIVACY_TO_ENTITLEMENTS_MAPPING.get(plist_key, ())

            # Non-sandboxed hardened runtime apps require audio-input rather than microphone.
            if plist_key == "NSMicrophoneUsageDescription":
                mic_key = (
                    "com.apple.security.device.microphone"
                    if is_sandboxed
                    else "com.apple.security.device.audio-input"
                )
                entitlements[mic_key] = True
                continue

            for entitlement_key in mapped_keys:
                if entitlement_key:
                    entitlements[entitlement_key] = True

        return entitlements

    @staticmethod
    def _add_sandbox_entitlements(
        entitlements: Dict[str, Any], macos_config: Dict[str, Any]
    ) -> None:
        if any(
            key in macos_config
            for key in (
                "desktop_folder_usage_description",
                "documents_folder_usage_description",
                "downloads_folder_usage_description",
            )
        ):
            entitlements["com.apple.security.files.user-selected.read-write"] = True

        if macos_config.get("downloads_folder_usage_description"):
            entitlements["com.apple.security.files.downloads.read-write"] = True
        if macos_config.get("photo_library_usage_description"):
            entitlements["com.apple.security.assets.pictures.read-only"] = True
        if macos_config.get("photo_library_add_usage_description"):
            entitlements["com.apple.security.assets.pictures.read-write"] = True

    @staticmethod
    def _add_runtime_entitlements(
        entitlements: Dict[str, Any],
        macos_config: Dict[str, Any],
        is_sandboxed: bool,
    ) -> None:
        # Non-sandboxed PyInstaller apps commonly load embedded libpython and wheel dylibs;
        # enable disable-library-validation by default unless explicitly set to False.
        disable_lib_val = macos_config.get("disable_library_validation")
        if disable_lib_val is True or (disable_lib_val is None and not is_sandboxed):
            entitlements["com.apple.security.cs.disable-library-validation"] = True

        runtime_flags = (
            ("allow_jit", "com.apple.security.cs.allow-jit"),
            (
                "allow_unsigned_executable_memory",
                "com.apple.security.cs.allow-unsigned-executable-memory",
            ),
            (
                "allow_dyld_environment_variables",
                "com.apple.security.cs.allow-dyld-environment-variables",
            ),
        )
        for cfg_key, entitlement_key in runtime_flags:
            if macos_config.get(cfg_key):
                entitlements[entitlement_key] = True

    @staticmethod
    def _add_development_entitlements(entitlements: Dict[str, Any]) -> None:
        dev_keys = (
            "com.apple.security.get-task-allow",
            "com.apple.security.cs.allow-jit",
            "com.apple.security.cs.allow-unsigned-executable-memory",
            "com.apple.security.cs.disable-library-validation",
            "com.apple.security.cs.allow-dyld-environment-variables",
            "com.apple.security.files.user-selected.read-write",
            "com.apple.security.files.documents.read-write",
            "com.apple.security.files.downloads.read-write",
            "com.apple.security.files.home.read-write",
            "com.apple.security.automation.apple-events",
        )
        for key in dev_keys:
            entitlements[key] = True

    @staticmethod
    def _add_special_entitlements(
        entitlements: Dict[str, Any], macos_config: Dict[str, Any]
    ) -> None:
        if macos_config.get("apple_events_usage_description"):
            scripting_targets = {
                "com.apple.finder": ["com.apple.events.appleevents"],
                "com.apple.systemevents": ["com.apple.events.appleevents"],
            }
            if isinstance(macos_config.get("scripting_targets"), dict):
                scripting_targets.update(macos_config["scripting_targets"])
            entitlements["com.apple.security.scripting-targets"] = scripting_targets

        app_groups = macos_config.get("app_groups")
        if isinstance(app_groups, list):
            entitlements["com.apple.security.application-groups"] = app_groups

        if macos_config.get("print_access"):
            entitlements["com.apple.security.print"] = True

    @staticmethod
    def validate_entitlements_file(path: Path) -> None:
        """Verify *path* parses as a valid Apple plist dictionary."""
        try:
            with open(path, "rb") as handle:
                data = plistlib.load(handle)
        except (OSError, plistlib.InvalidFileException, ValueError) as exc:
            raise ValueError(f"entitlements.plist 文件无效 ({path}): {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"entitlements.plist 根节点必须为 dict: {path}")

    def generate_entitlements_file(
        self, macos_config: Dict[str, Any], output_path: Path, development: bool = False
    ) -> bool:
        try:
            content = self.generate_entitlements(macos_config, development)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(content, encoding="utf-8")
            return True
        except OSError as exc:
            logutil.error(f"写入 entitlements.plist 失败: {exc}")
            return False

    def get_required_entitlements_summary(
        self, macos_config: Dict[str, Any]
    ) -> Dict[str, List[str]]:
        grouped: Dict[str, List[str]] = {}
        for config_key, description in macos_config.items():
            if not description or config_key not in self.CONFIG_TO_PLIST_MAPPING:
                continue
            category, label = _PERMISSION_META.get(
                config_key, ("其他权限", config_key)
            )
            grouped.setdefault(category, []).append(label)
        return grouped
