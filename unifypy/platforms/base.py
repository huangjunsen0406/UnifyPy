#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Abstract base class for OS-specific installer packagers."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

from unifypy.core.config import extract_platform_section
from unifypy.core.environment import EnvironmentManager
from unifypy.core.platforms import normalize_platform
from unifypy.utils.cache_manager import CacheManager


class BasePackager(ABC):
    """Base contract and shared utilities for all platform format packagers."""

    stage_name: str = "安装包生成"

    def __init__(
        self,
        progress_manager,
        runner,
        tool_manager,
        config: Dict[str, Any],
        config_file_path: Optional[str] = None,
        project_dir: Optional[Any] = None,
        cache_manager: Optional[CacheManager] = None,
    ):
        self.progress = progress_manager
        self.runner = runner
        self.tool_manager = tool_manager
        self.config: Dict[str, Any] = config
        self.build_config: Dict[str, Any] = config
        self.config_file_path: str = config_file_path or "build.json"
        self.current_platform: str = normalize_platform()

        resolved_project = Path(project_dir).resolve() if project_dir else Path.cwd()
        self.project_dir: Path = resolved_project
        self.env_manager = EnvironmentManager(str(resolved_project))
        self.cache_manager: Optional[CacheManager] = cache_manager

    def get_cache_manager(self) -> CacheManager:
        """Return injected ``CacheManager`` or lazily create one bound to ``project_dir``."""
        if self.cache_manager is None:
            self.cache_manager = CacheManager(str(self.project_dir))
        return self.cache_manager

    @abstractmethod
    def get_supported_formats(self) -> List[str]:
        """Return format identifiers handled by this packager (e.g. ``['dmg']``)."""

    def can_package_format(self, format_type: str) -> bool:
        return format_type.lower() in self.get_supported_formats()

    @abstractmethod
    def package(self, format_type: str, source_path: Path, output_path: Path) -> bool:
        """Build installer *output_path* from PyInstaller output *source_path*."""

    def validate_config(self, format_type: str) -> List[str]:
        return []

    def get_output_filename(
        self,
        format_type: str,
        app_name: str,
        version: str,
        use_modern_naming: bool = False,
    ) -> str:
        if use_modern_naming and format_type not in ("deb", "rpm"):
            return self.env_manager.get_modern_filename(app_name, version, format_type)
        return self.env_manager.get_legacy_format_filename(
            app_name, version, format_type
        )

    @staticmethod
    def ensure_output_dir(output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)

    def get_format_config(self, format_type: str) -> Dict[str, Any]:
        platform_section = extract_platform_section(self.config, self.current_platform)
        section = platform_section.get(format_type, {})
        return section if isinstance(section, dict) else {}

    # Clearer alias for internal callers
    get_format_options = get_format_config
