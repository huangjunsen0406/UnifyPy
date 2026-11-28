#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lifecycle plugin building OS-specific installers and optional macOS notarization."""

from pathlib import Path
from typing import List

from unifypy.core.event_bus import EventBus
from unifypy.core.events import GENERATE_INSTALLERS
from unifypy.core.formats import resolve_requested_formats
from unifypy.core.plugin import BasePlugin
from unifypy.utils.parallel_builder import ParallelBuilder

STAGE_NAME = "安装包生成"


class PackagingPlugin(BasePlugin):
    name = "packaging"
    priority = 60

    def register(self, bus: EventBus) -> None:
        bus.subscribe(
            GENERATE_INSTALLERS, self.generate_installers, priority=self.priority
        )

    def generate_installers(self, ctx) -> None:
        if getattr(ctx.args, "skip_installer", False):
            return

        if ctx.progress:
            ctx.progress.start_stage(STAGE_NAME, "生成平台安装包")

        platform = ctx.config.current_platform
        requested_formats = self._get_requested_formats(ctx, platform)
        if not requested_formats:
            if ctx.progress:
                ctx.progress.warning(f"未指定 {platform} 平台的安装包格式")
                ctx.progress.complete_stage(STAGE_NAME)
            return

        source_artifact = self._resolve_source_artifact(ctx, platform)
        resolved_build_config = ctx.config.preprocess_paths(ctx.config.merged_config)

        total_formats = len(requested_formats)
        success_count = 0

        if getattr(ctx.args, "parallel", False) and total_formats > 1:
            try:
                with ParallelBuilder(ctx.progress, ctx.args.max_workers) as builder:
                    results = builder.build_multiple_formats(
                        platform,
                        requested_formats,
                        ctx.packager_registry,
                        source_artifact,
                        ctx.installer_dir,
                        resolved_build_config,
                        config_file_path=getattr(ctx.config, "config_path", None),
                        project_dir=ctx.project_dir,
                        cache_manager=ctx.cache_manager,
                    )
                    success_count = sum(1 for ok in results.values() if ok)
            except Exception as exc:
                if ctx.progress:
                    ctx.progress.on_error(RuntimeError(f"并行构建失败: {exc}"), STAGE_NAME)
        else:
            for index, fmt in enumerate(requested_formats, start=1):
                weight = int(80 * index / total_formats)
                if self._build_single_format(
                    ctx, platform, fmt, source_artifact, resolved_build_config, weight
                ):
                    success_count += 1

        if success_count == 0:
            err = RuntimeError("所有格式的安装包生成均失败")
            if ctx.progress:
                ctx.progress.on_error(err, STAGE_NAME)
        elif success_count < total_formats and ctx.progress:
            ctx.progress.warning(f"部分安装包生成失败 ({success_count}/{total_formats} 成功)")

        if getattr(ctx.args, "notarize", False) and success_count > 0:
            self._maybe_notarize(ctx, platform, source_artifact)

        if ctx.progress:
            ctx.progress.complete_stage(STAGE_NAME)

    @staticmethod
    def _resolve_source_artifact(ctx, platform: str) -> Path:
        app_name = ctx.config.get("name")
        if ctx.config.get_pyinstaller_config().get("onefile"):
            ext = ctx.file_ops.get_executable_extension()
            return ctx.dist_dir / f"{app_name}{ext}"

        if platform == "macos":
            display_name = ctx.config.get("display_name")
            if display_name and (ctx.dist_dir / f"{display_name}.app").exists():
                return ctx.dist_dir / f"{display_name}.app"
            return ctx.dist_dir / f"{app_name}.app"

        return ctx.dist_dir / app_name

    def _build_single_format(
        self,
        ctx,
        platform: str,
        format_type: str,
        source_artifact: Path,
        resolved_build_config: dict,
        progress_weight: int,
    ) -> bool:
        packager_class = ctx.packager_registry.get_packager(platform, format_type)
        if not packager_class:
            if ctx.progress:
                ctx.progress.warning(f"不支持的打包格式: {platform}/{format_type}")
            return False

        packager = packager_class(
            ctx.progress,
            ctx.runner,
            ctx.tool_manager,
            resolved_build_config,
            getattr(ctx.config, "config_path", None),
            project_dir=ctx.project_dir,
            cache_manager=ctx.cache_manager,
        )

        validation_errors = packager.validate_config(format_type)
        if validation_errors and ctx.progress:
            for err in validation_errors:
                ctx.progress.warning(f"{format_type.upper()} 配置提示: {err}")

        app_name = ctx.config.get("name")
        version = ctx.config.get("version")
        output_path = ctx.installer_dir / packager.get_output_filename(
            format_type, app_name, version
        )

        if ctx.progress:
            ctx.progress.update_stage(
                STAGE_NAME, 0, f"构建 {format_type.upper()} 安装包"
            )

        try:
            if packager.package(format_type, source_artifact, output_path):
                if ctx.progress:
                    ctx.progress.update_stage(STAGE_NAME, progress_weight)
                    ctx.progress.success(f"已生成 {format_type.upper()}: {output_path}")
                return True
            if ctx.progress:
                ctx.progress.warning(f"{format_type.upper()} 安装包生成失败")
            return False
        except Exception as exc:
            if ctx.progress:
                ctx.progress.on_error(
                    RuntimeError(f"{format_type.upper()} 打包失败: {exc}"), STAGE_NAME
                )
            return False

    def _maybe_notarize(self, ctx, platform: str, source_artifact: Path) -> None:
        from unifypy.utils.macos_notarize import (
            can_notarize,
            credentials_ready,
            notarize_and_staple,
            resolve_notarize_credentials,
        )

        if platform != "macos":
            if ctx.progress:
                ctx.progress.warning("--notarize 仅支持 macOS 主机构建，已跳过")
            return

        if not can_notarize():
            err = RuntimeError("xcrun notarytool 不可用，请安装 Xcode Command Line Tools。")
            if ctx.progress:
                ctx.progress.on_error(err, "macOS 公证")
            raise err

        raw_or_merged = (
            getattr(ctx.config, "merged_config", None)
            or getattr(ctx.config, "raw_config", None)
            or {}
        )
        creds = resolve_notarize_credentials(raw_or_merged)
        if not credentials_ready(creds):
            err = RuntimeError(
                "缺少公证凭据。请配置 platforms.macos.notarize 或环境变量 "
                "UNIFYPY_APPLE_ID / UNIFYPY_TEAM_ID / UNIFYPY_APPLE_PASSWORD "
                "或 UNIFYPY_NOTARY_PROFILE（注意：ad-hoc 签名无法公证）。"
            )
            if ctx.progress:
                ctx.progress.on_error(err, "macOS 公证")
            raise err

        target = self._locate_notarize_target(ctx, source_artifact)
        if target is None or not target.exists():
            err = RuntimeError("未找到可公证的 .dmg 或 .app 产物")
            if ctx.progress:
                ctx.progress.on_error(err, "macOS 公证")
            raise err

        try:
            notarize_and_staple(
                target,
                apple_id=creds.get("apple_id"),
                team_id=creds.get("team_id"),
                password=creds.get("password"),
                profile=creds.get("profile"),
                progress=ctx.progress,
            )
        except Exception as exc:
            if ctx.progress:
                ctx.progress.on_error(exc, "macOS 公证")
            raise

    @staticmethod
    def _locate_notarize_target(ctx, source_artifact: Path):
        if ctx.installer_dir and ctx.installer_dir.exists():
            dmgs = sorted(ctx.installer_dir.glob("*.dmg"))
            if dmgs:
                return dmgs[-1]

        app_name = ctx.config.get("name")
        display_name = ctx.config.get("display_name")
        candidates = []
        if display_name:
            candidates.append(ctx.dist_dir / f"{display_name}.app")
        candidates.append(ctx.dist_dir / f"{app_name}.app")
        candidates.append(source_artifact)

        for candidate in candidates:
            if candidate and Path(candidate).exists():
                return Path(candidate)
        return None

    @staticmethod
    def _get_requested_formats(ctx, platform: str) -> List[str]:
        platform_config = ctx.config.get_platform_config(platform)
        is_supported = (
            ctx.packager_registry.is_format_supported
            if ctx.packager_registry
            else None
        )
        return resolve_requested_formats(
            platform,
            cli_format=getattr(ctx.args, "format", None),
            platform_config=platform_config,
            is_format_supported=is_supported,
        )
