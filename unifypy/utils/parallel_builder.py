#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Concurrent multi-format installer builder using a thread pool."""

import concurrent.futures
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from unifypy.utils.command_runner import SilentRunner
from unifypy.utils.tool_manager import ToolManager

STAGE_NAME = "安装包生成"


class ParallelBuilder:
    """Build multiple installer formats concurrently on the current host OS."""

    def __init__(self, progress_manager, max_workers: Optional[int] = None):
        self.progress = progress_manager
        self.max_workers: int = max_workers or min(4, (os.cpu_count() or 1) + 1)
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self.generated_outputs: Dict[str, Path] = {}

    def __enter__(self) -> "ParallelBuilder":
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=self.max_workers
        )
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=True)
            self._executor = None

    def build_multiple_formats(
        self,
        platform: str,
        formats: List[str],
        packager_registry,
        source_path: Path,
        output_dir: Path,
        build_config: Dict[str, Any],
        config_file_path: Optional[str] = None,
        project_dir: Optional[Path] = None,
        cache_manager=None,
    ) -> Dict[str, bool]:
        if self._executor is None:
            raise RuntimeError("ParallelBuilder must be used as a context manager")

        futures: List[tuple] = []
        for format_type in formats:
            packager_cls = packager_registry.get_packager(platform, format_type)
            if not packager_cls:
                if self.progress:
                    self.progress.warning(f"不支持的打包格式: {platform}/{format_type}")
                continue

            future = self._executor.submit(
                self._run_worker,
                packager_cls,
                format_type,
                source_path,
                output_dir,
                build_config,
                config_file_path,
                project_dir,
                cache_manager,
            )
            futures.append((format_type, future))

        results: Dict[str, bool] = {}
        self.generated_outputs = {}
        total = len(futures)
        for index, (format_type, future) in enumerate(futures, start=1):
            try:
                ok, output_path = future.result(timeout=600)
                results[format_type] = ok
                if ok and output_path:
                    self.generated_outputs[format_type] = output_path
                if self.progress:
                    progress_pct = int(80 * index / max(1, total))
                    self.progress.update_stage(STAGE_NAME, progress_pct)
                    if ok and output_path:
                        self.progress.success(f"已生成 {format_type.upper()}: {output_path}")
            except concurrent.futures.TimeoutError:
                if self.progress:
                    self.progress.on_error(
                        RuntimeError(f"{format_type.upper()} 打包超时"), STAGE_NAME
                    )
                results[format_type] = False
            except Exception as exc:
                if self.progress:
                    self.progress.on_error(
                        RuntimeError(f"{format_type.upper()} 打包失败: {exc}"), STAGE_NAME
                    )
                results[format_type] = False

        return results

    def _run_worker(
        self,
        packager_cls,
        format_type: str,
        source_path: Path,
        output_dir: Path,
        build_config: Dict[str, Any],
        config_file_path: Optional[str],
        project_dir: Optional[Path],
        cache_manager,
    ) -> tuple:
        runner = SilentRunner(self.progress)
        tool_manager = ToolManager(
            project_dir=str(project_dir) if project_dir is not None else None,
            cache_manager=cache_manager,
        )
        packager = packager_cls(
            self.progress,
            runner,
            tool_manager,
            build_config,
            config_file_path,
            project_dir=project_dir,
            cache_manager=cache_manager,
        )
        app_name = build_config.get("name", "myapp")
        version = build_config.get("version", "1.0.0")
        output_path = output_dir / packager.get_output_filename(
            format_type, app_name, version
        )
        ok = packager.package(format_type, source_path, output_path)
        return ok, output_path
