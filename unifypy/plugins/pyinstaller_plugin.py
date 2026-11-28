#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin generating .spec files, invoking PyInstaller, and running macOS post-processing."""

from pathlib import Path
from typing import List

from unifypy.core.event_bus import EventBus
from unifypy.core.events import BUILD_EXECUTABLE
from unifypy.core.plugin import BasePlugin
from unifypy.platforms.macos.post_processor import MacOSPostProcessor
from unifypy.pyinstaller.config_builder import PyInstallerConfigBuilder
from unifypy.utils.info_plist_updater import InfoPlistUpdater
from unifypy.utils.macos_codesign import MacOSCodeSigner, resolve_codesign_identity
from unifypy.utils.progress_callback_factory import ProgressCallbackFactory

STAGE_NAME = "可执行文件构建"


class PyInstallerPlugin(BasePlugin):
    name = "pyinstaller"
    priority = 50

    def register(self, bus: EventBus) -> None:
        bus.subscribe(BUILD_EXECUTABLE, self.build_executable, priority=self.priority)

    def build_executable(self, ctx) -> None:
        if getattr(ctx.args, "skip_exe", False):
            return

        if ctx.progress:
            ctx.progress.start_stage(STAGE_NAME, "PyInstaller 打包")

        is_verbose = bool(getattr(ctx.args, "verbose", False))
        progress_cb = ProgressCallbackFactory.create_callback(
            ctx.progress, verbose=is_verbose
        )

        builder = PyInstallerConfigBuilder(
            current_platform=ctx.config.current_platform,
            verbose=is_verbose,
            progress_callback=progress_cb,
            project_dir=ctx.project_dir,
        )
        mac_processor = MacOSPostProcessor(
            InfoPlistUpdater(verbose=is_verbose),
            MacOSCodeSigner(verbose=is_verbose),
            builder,
            verbose=is_verbose,
        )

        if mac_processor.is_macos():
            updated = mac_processor.prepare_entitlements_config(
                ctx.config, ctx.project_dir, ctx.args
            )
            if updated and isinstance(updated.get("pyinstaller"), dict):
                ctx.config.merged_config.setdefault("pyinstaller", {}).update(
                    updated["pyinstaller"]
                )

        spec_file = self._ensure_spec_file(ctx, builder)
        command = self.build_pyinstaller_command(spec_file)

        success = ctx.runner.run_command(
            command,
            stage=STAGE_NAME,
            step_description="运行 PyInstaller",
            step_weight=70,
            capture_output=True,
            shell=False,
            cwd=str(ctx.project_dir),
        )
        if not success:
            raise self._pyinstaller_failure_error(ctx)

        self._verify_output(ctx)

        if mac_processor.is_macos():
            app_name = ctx.config.get("name")
            mac_processor.process_built_app(
                app_name, ctx.dist_dir, ctx.config, ctx.project_dir
            )

        if ctx.progress:
            ctx.progress.complete_stage(STAGE_NAME)

    def _ensure_spec_file(
        self, ctx, builder: PyInstallerConfigBuilder
    ) -> Path:
        app_name = ctx.config.get("name")
        spec_file = ctx.project_dir / f"{app_name}.spec"
        platform = ctx.config.current_platform

        current_hash = (
            ctx.cache_manager.calculate_config_hash(ctx.config.merged_config, platform)
            if ctx.cache_manager
            else None
        )
        stored_hash = (
            ctx.cache_manager.load_cached_hash(platform) if ctx.cache_manager else None
        )

        force_clean = bool(getattr(ctx.args, "clean", False))
        if (
            not force_clean
            and spec_file.exists()
            and current_hash
            and current_hash == stored_hash
        ):
            if ctx.progress:
                ctx.progress.info(f"复用未变更配置: {spec_file}")
            return spec_file

        spec_input = {
            "name": app_name,
            "display_name": ctx.config.get("display_name"),
            "version": ctx.config.get("version"),
            "icon": ctx.config.get("icon"),
            "publisher": ctx.config.get("publisher", ""),
            **ctx.config.get_pyinstaller_config(),
        }
        if spec_input.get("icon"):
            spec_input = builder.convert_icon_for_platform(spec_input, ctx.project_dir)
        if platform == "macos" and not spec_input.get("codesign_identity"):
            resolved_identity = resolve_codesign_identity(ctx.config)
            if resolved_identity:
                spec_input["codesign_identity"] = resolved_identity
        platforms_map = ctx.config.merged_config.get("platforms")
        if isinstance(platforms_map, dict) and platforms_map:
            spec_input["platforms"] = platforms_map

        spec_content = builder.build_spec_file_content(
            spec_input, ctx.config.get("entry")
        )
        spec_file.write_text(spec_content, encoding="utf-8")

        if ctx.progress:
            ctx.progress.info(f"已生成配置: {spec_file}")
        if ctx.cache_manager and current_hash:
            ctx.cache_manager.save_config_hash(current_hash, platform)

        return spec_file

    @staticmethod
    def build_pyinstaller_command(spec_file: Path) -> List[str]:
        """Build the pyinstaller argv (always overwrite existing dist output via -y)."""
        return ["pyinstaller", "-y", str(spec_file)]

    def _pyinstaller_failure_error(self, ctx) -> RuntimeError:
        stdout = getattr(ctx.runner, "last_stdout", None) or ""
        stderr = getattr(ctx.runner, "last_stderr", None) or ""
        combined = f"{stdout}\n{stderr}".lower()

        if any(
            phrase in combined
            for phrase in ("is not empty", "not empty", "remove the output directory")
        ):
            return RuntimeError(
                "PyInstaller 打包失败：输出目录非空。"
                "请使用 `unifypy <project_dir> --clean` 清理后重试；"
                "UnifyPy 已在 pyinstaller 命令中传入 `-y`（noconfirm）以覆盖已有输出。"
            )

        return RuntimeError("PyInstaller打包失败")

    def _verify_output(self, ctx) -> None:
        app_name = ctx.config.get("name")
        is_onefile = bool(ctx.config.get_pyinstaller_config().get("onefile"))
        platform = getattr(ctx.config, "current_platform", None)
        exe_ext = ctx.file_ops.get_executable_extension()

        if is_onefile:
            exe_path = ctx.dist_dir / f"{app_name}{exe_ext}"
            if not exe_path.exists():
                raise RuntimeError(f"PyInstaller输出文件不存在: {exe_path}")
            return

        if platform == "macos":
            candidates = [ctx.dist_dir / f"{app_name}.app"]
            display_name = ctx.config.get("display_name")
            if display_name and display_name != app_name:
                candidates.insert(0, ctx.dist_dir / f"{display_name}.app")
            if any(candidate.exists() for candidate in candidates):
                return
            hint = f" (或 {candidates[0]})" if len(candidates) > 1 else ""
            raise RuntimeError(f"PyInstaller输出文件不存在: {candidates[-1]}{hint}")

        exe_path = ctx.dist_dir / app_name / f"{app_name}{exe_ext}"
        if not exe_path.exists():
            raise RuntimeError(f"PyInstaller输出文件不存在: {exe_path}")
