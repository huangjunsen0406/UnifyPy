#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Interactive configuration wizard generating validated build.json files."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from unifypy.core.platforms import normalize_platform

from .config_definitions import (
    LINUX_DESKTOP_CATEGORIES,
    MACOS_APP_CATEGORIES,
    MACOS_PERMISSIONS,
    WINDOWS_LANGUAGES,
)
from .input_handlers import InputHandler
from .interactive_menu import InteractiveMenu
from .project_scanner import ProjectScanner
from .terminal_keys import style

_PLATFORM_LABELS = {
    "macos": "macOS",
    "windows": "Windows",
    "linux": "Linux",
}


def _print_section(title: str) -> None:
    print(f"\n{style('cyan', '==>')} {style('bold', title)}")


class InteractiveWizard:
    """Guide users step-by-step to produce a valid ``build.json`` file."""

    def __init__(self, project_dir: str = "."):
        self.project_dir: Path = Path(project_dir).resolve()
        self.build_config: Dict[str, Any] = {}
        self.selected_platforms: List[str] = []
        self.current_platform: str = normalize_platform()

    def run(self) -> Optional[Path]:
        try:
            print(
                f"\n{style('bold', 'UnifyPy 配置向导')} "
                f"{style('gray', '· 输入 ? 查看字段说明，Ctrl+C 随时退出')}"
            )

            self._collect_basic_info()
            self._select_target_platforms()
            self._configure_pyinstaller()

            platforms_section: Dict[str, Any] = {}
            if "macos" in self.selected_platforms:
                platforms_section["macos"] = self._configure_macos()
            if "windows" in self.selected_platforms:
                platforms_section["windows"] = self._configure_windows()
            if "linux" in self.selected_platforms:
                platforms_section["linux"] = self._configure_linux()
            self.build_config["platforms"] = platforms_section

            self._print_summary()

            if not InputHandler.confirm("保存配置到 build.json?", default=True):
                InputHandler.warning("已取消保存")
                return None

            config_path = self._save_config()
            InputHandler.success(f"配置已写入: {config_path}")
            InputHandler.info("后续可直接编辑 build.json 补充 hidden_import、签名等高级项")
            return config_path

        except (KeyboardInterrupt, EOFError):
            print()
            InputHandler.warning("已取消向导")
            return None
        except OSError as exc:
            InputHandler.error(f"保存配置失败: {exc}")
            return None

    def _collect_basic_info(self) -> None:
        _print_section("基础信息")
        InputHandler.info(f"目标项目目录: {self.project_dir}")

        entry = InputHandler.text(
            "入口文件 (entry)",
            default="main.py",
            required=True,
            help_text="Python 主入口脚本相对路径",
        )
        self.build_config["entry"] = entry

        name = InputHandler.text(
            "应用标识名 (name)",
            default=Path(entry).stem,
            required=True,
            help_text="用于生成可执行文件名与包名（建议使用英文/连字符）",
        )
        self.build_config["name"] = name

        display_name = InputHandler.text(
            "应用显示名 (display_name)",
            default=name,
            help_text="桌面快捷方式与安装界面展示的名称，支持中文",
        )
        if display_name:
            self.build_config["display_name"] = display_name

        self.build_config["version"] = InputHandler.text(
            "版本号 (version)",
            default="1.0.0",
            required=True,
            help_text="语义化版本号，例如 1.0.0",
        )

        publisher = InputHandler.text("发布者 (publisher)", help_text="个人或团队/公司名称")
        if publisher:
            self.build_config["publisher"] = publisher

        description = InputHandler.text("应用简介 (description)", help_text="简短描述，用于 Linux 包信息")
        if description:
            self.build_config["description"] = description

        icon = InputHandler.text(
            "应用图标路径 (icon)",
            default="assets/icon.png",
            help_text="支持 .png / .ico / .icns，打包时会自动按平台转换",
        )
        if icon:
            self.build_config["icon"] = icon

    def _select_target_platforms(self) -> None:
        _print_section("目标平台")
        menu = InteractiveMenu()
        options = [
            ("macos", "macOS (DMG 磁盘映像)"),
            ("windows", "Windows (Inno Setup EXE / WiX MSI)"),
            ("linux", "Linux (DEB / RPM / AppImage)"),
        ]
        chosen = menu.show_menu(
            "选择要写入配置的目标平台",
            options,
            selected_items=[self.current_platform],
        )
        self.selected_platforms = chosen or [self.current_platform]
        labels = [_PLATFORM_LABELS[p] for p in self.selected_platforms]
        InputHandler.success(f"目标平台: {', '.join(labels)}")

    def _configure_pyinstaller(self) -> None:
        _print_section("PyInstaller 构建选项")
        onefile = InputHandler.confirm(
            "启用单文件模式 (onefile)?",
            default=False,
            help_text="Yes 生成单个可执行文件；No 生成目录（启动更快，macOS .app 推荐 No）",
        )
        windowed = InputHandler.confirm(
            "隐藏控制台窗口 (windowed / GUI 应用)?",
            default=False,
            help_text="GUI 桌面应用选 Yes，命令行工具选 No",
        )

        py_section: Dict[str, Any] = {
            "onefile": onefile,
            "windowed": windowed,
            "clean": True,
            "noconfirm": True,
        }

        candidates = ProjectScanner.scan_directories(self.project_dir)
        if candidates:
            menu = InteractiveMenu()
            items = [
                (d["value"], f"{d['label']}  {style('gray', d['hint'])}")
                for d in candidates
            ]
            defaults = [d["value"] for d in candidates if d.get("checked")]
            selected_dirs = menu.show_menu("选择需随包附带的数据目录", items, selected_items=defaults)
            if selected_dirs:
                py_section["add_data"] = [f"{d}:{d}" for d in selected_dirs]
                InputHandler.success(f"附带数据目录: {', '.join(selected_dirs)}")

        self.build_config["pyinstaller"] = py_section

    def _configure_macos(self) -> Dict[str, Any]:
        _print_section("macOS 平台配置")
        slug_name = self.build_config.get("name", "myapp").lower().replace(" ", "-")
        slug_pub = (
            (self.build_config.get("publisher") or "company")
            .lower()
            .replace(" ", "")
        )
        default_bundle = f"com.{slug_pub}.{slug_name}"

        macos_cfg: Dict[str, Any] = {
            "bundle_identifier": InputHandler.text(
                "Bundle Identifier",
                default=default_bundle,
                help_text="反向域名格式，如 com.company.myapp",
            ),
            "minimum_system_version": InputHandler.text(
                "最低 macOS 版本",
                default="10.15",
                help_text="LSMinimumSystemVersion，如 10.15 或 11.0",
            ),
        }

        category = InteractiveMenu().show_single_choice_menu(
            "选择 macOS 应用分类",
            list(MACOS_APP_CATEGORIES.items()),
            default_key="productivity",
        )
        if category:
            macos_cfg["category"] = f"public.app-category.{category}"

        perm_items = [
            (key, f"{meta['label']}  {style('gray', meta['hint'])}")
            for key, meta in MACOS_PERMISSIONS.items()
        ]
        chosen_perms = InteractiveMenu().show_menu(
            "选择所需的 macOS 系统隐私权限", perm_items, selected_items=[]
        )
        for perm_key in chosen_perms:
            macos_cfg[f"{perm_key}_usage_description"] = MACOS_PERMISSIONS[perm_key][
                "default_description"
            ]
        if chosen_perms:
            InputHandler.success(f"已添加 {len(chosen_perms)} 项隐私权限声明")

        pub_label = self.build_config.get("publisher") or "Company"
        copyright_notice = InputHandler.text(
            "版权声明 (copyright)",
            default=f"Copyright © {pub_label}. All rights reserved.",
        )
        if copyright_notice:
            macos_cfg["copyright"] = copyright_notice

        title = self.build_config.get("display_name") or self.build_config.get("name")
        macos_cfg["dmg"] = {
            "volname": f"{title} Installer",
            "window_size": [600, 420],
            "icon_size": 100,
            "format": "UDZO",
        }
        return macos_cfg

    def _configure_windows(self) -> Dict[str, Any]:
        _print_section("Windows 平台配置")
        inno_opts: Dict[str, Any] = {
            "create_desktop_icon": InputHandler.confirm("创建桌面快捷方式?", default=True),
            "create_start_menu_icon": InputHandler.confirm("创建开始菜单快捷方式?", default=True),
            "run_after_install": InputHandler.confirm("安装完成后提示立即运行?", default=True),
        }

        chosen_langs = InteractiveMenu().show_menu(
            "选择安装界面语言",
            list(WINDOWS_LANGUAGES.items()),
            selected_items=["chinesesimplified", "english"],
        )
        if chosen_langs:
            inno_opts["languages"] = chosen_langs

        return {"inno_setup": inno_opts}

    def _configure_linux(self) -> Dict[str, Any]:
        _print_section("Linux 平台配置")
        format_options = [
            ("deb", "DEB (Debian / Ubuntu)"),
            ("rpm", "RPM (RHEL / Fedora / CentOS)"),
            ("appimage", "AppImage (单文件免安装)"),
        ]
        selected_formats = (
            InteractiveMenu().show_menu(
                "选择 Linux 打包格式", format_options, selected_items=["deb"]
            )
            or ["deb"]
        )

        default_pkg = (
            self.build_config.get("name", "myapp")
            .lower()
            .replace("_", "-")
            .replace(" ", "-")
        )
        package_name = InputHandler.text(
            "Linux 包名 (package)",
            default=default_pkg,
            help_text="遵循 Debian 规范：小写字母、数字、连字符",
        )

        chosen_cats = (
            InteractiveMenu().show_menu(
                "选择桌面菜单分类 (Categories)",
                list(LINUX_DESKTOP_CATEGORIES.items()),
                selected_items=["Utility"],
            )
            or ["Utility"]
        )
        categories_str = ";".join(chosen_cats) + ";"
        summary_text = (
            self.build_config.get("description")
            or self.build_config.get("display_name")
            or package_name
        )

        linux_cfg: Dict[str, Any] = {"formats": selected_formats}
        if "deb" in selected_formats:
            linux_cfg["deb"] = {
                "package": package_name,
                "section": "utils",
                "priority": "optional",
                "create_desktop_file": True,
                "categories": categories_str,
            }
        if "rpm" in selected_formats:
            linux_cfg["rpm"] = {
                "name": package_name,
                "summary": summary_text,
                "license": "MIT",
                "categories": categories_str,
            }
        if "appimage" in selected_formats:
            linux_cfg["appimage"] = {
                "name": package_name,
                "categories": categories_str,
            }
        return linux_cfg

    def _print_summary(self) -> None:
        _print_section("配置摘要")
        py_cfg = self.build_config.get("pyinstaller", {})
        mode_str = "单文件 (onefile)" if py_cfg.get("onefile") else "目录模式 (onedir)"
        win_str = "窗口模式 (windowed)" if py_cfg.get("windowed") else "控制台模式 (console)"
        plat_str = ", ".join(_PLATFORM_LABELS[p] for p in self.selected_platforms)

        print(f"  应用名称  {self.build_config.get('name')} ({self.build_config.get('version')})")
        print(f"  入口脚本  {self.build_config.get('entry')}")
        print(f"  构建模式  {mode_str} · {win_str}")
        print(f"  目标平台  {plat_str}\n")

    def _save_config(self) -> Path:
        config_path = self.project_dir / "build.json"
        config_path.write_text(
            json.dumps(self.build_config, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return config_path
