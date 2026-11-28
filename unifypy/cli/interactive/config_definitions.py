#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Static option catalogs used by the interactive configuration wizard."""

from typing import Dict

MACOS_PERMISSIONS: Dict[str, Dict[str, str]] = {
    "microphone": {
        "key": "NSMicrophoneUsageDescription",
        "label": "Microphone (麦克风)",
        "hint": "录音、语音识别",
        "default_description": "此应用需要访问麦克风以实现录音与语音交互功能",
    },
    "camera": {
        "key": "NSCameraUsageDescription",
        "label": "Camera (摄像头)",
        "hint": "拍照、视频通话",
        "default_description": "此应用需要访问摄像头以实现拍照或视频采集功能",
    },
    "speech_recognition": {
        "key": "NSSpeechRecognitionUsageDescription",
        "label": "Speech Recognition (语音识别)",
        "hint": "语音转文字",
        "default_description": "此应用需要使用语音识别服务以解析语音指令",
    },
    "local_network": {
        "key": "NSLocalNetworkUsageDescription",
        "label": "Local Network (本地网络)",
        "hint": "局域网访问",
        "default_description": "此应用需要访问本地网络以发现并连接局域网服务",
    },
    "audio": {
        "key": "NSAppleMusicUsageDescription",
        "label": "Audio (媒体库音频)",
        "hint": "音频媒体访问",
        "default_description": "此应用需要媒体音频权限以播放本地音频内容",
    },
    "accessibility": {
        "key": "NSAccessibilityUsageDescription",
        "label": "Accessibility (辅助功能)",
        "hint": "全局快捷键、自动化",
        "default_description": "此应用需要辅助功能权限以支持全局快捷键与自动化操作",
    },
    "documents_folder": {
        "key": "NSDocumentsFolderUsageDescription",
        "label": "Documents Folder (文稿目录)",
        "hint": "读写文稿",
        "default_description": "此应用需要访问文稿文件夹以读取与保存用户文件",
    },
    "downloads_folder": {
        "key": "NSDownloadsFolderUsageDescription",
        "label": "Downloads Folder (下载目录)",
        "hint": "管理下载文件",
        "default_description": "此应用需要访问下载文件夹以管理导出与下载文件",
    },
    "apple_events": {
        "key": "NSAppleEventsUsageDescription",
        "label": "Apple Events (应用间自动化)",
        "hint": "AppleScript 控制",
        "default_description": "此应用需要发送 Apple Events 以协同控制其他应用",
    },
    "calendars": {
        "key": "NSCalendarsUsageDescription",
        "label": "Calendars (日历)",
        "hint": "读写日程事件",
        "default_description": "此应用需要访问日历以读取与管理日程提醒",
    },
    "contacts": {
        "key": "NSContactsUsageDescription",
        "label": "Contacts (通讯录)",
        "hint": "读写联系人",
        "default_description": "此应用需要访问通讯录以查询联系人信息",
    },
    "location": {
        "key": "NSLocationUsageDescription",
        "label": "Location (位置)",
        "hint": "获取地理位置",
        "default_description": "此应用需要访问地理位置以提供本地化服务",
    },
    "photo_library": {
        "key": "NSPhotoLibraryUsageDescription",
        "label": "Photos (相册)",
        "hint": "访问图片库",
        "default_description": "此应用需要访问相册以选择与保存图像文件",
    },
}

MACOS_APP_CATEGORIES: Dict[str, str] = {
    "productivity": "public.app-category.productivity (效率工具)",
    "utilities": "public.app-category.utilities (实用工具)",
    "business": "public.app-category.business (商业)",
    "developer-tools": "public.app-category.developer-tools (开发者工具)",
    "education": "public.app-category.education (教育)",
    "entertainment": "public.app-category.entertainment (娱乐)",
    "graphics-design": "public.app-category.graphics-design (图形设计)",
    "music": "public.app-category.music (音乐)",
}

LINUX_DESKTOP_CATEGORIES: Dict[str, str] = {
    "Utility": "Utility (实用工具)",
    "Development": "Development (开发)",
    "AudioVideo": "AudioVideo (音视频)",
    "Network": "Network (网络)",
    "Office": "Office (办公)",
    "Graphics": "Graphics (图形)",
    "Education": "Education (教育)",
    "System": "System (系统)",
    "Settings": "Settings (设置)",
    "Game": "Game (游戏)",
}

WINDOWS_LANGUAGES: Dict[str, str] = {
    "chinesesimplified": "简体中文",
    "english": "English",
}
