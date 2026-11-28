#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shared build lifecycle state passed across EventBus handlers."""

from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from unifypy.core.config import ConfigManager
    from unifypy.core.environment import EnvironmentManager
    from unifypy.platforms.registry import PackagerRegistry
    from unifypy.utils.cache_manager import CacheManager
    from unifypy.utils.command_runner import SilentRunner
    from unifypy.utils.file_ops import FileOperations
    from unifypy.utils.progress import ProgressManager
    from unifypy.utils.tool_manager import ToolManager


class BuildContext:
    """Blackboard state populated progressively by lifecycle plugins."""

    def __init__(self, args: Any):
        self.args: Any = args
        self.project_dir: Path = Path(getattr(args, "project_dir", ".")).resolve()

        # Runtime services wired during ON_START / LOAD_CONFIG / ENVIRONMENT_CHECK
        self.progress: Optional["ProgressManager"] = None
        self.runner: Optional["SilentRunner"] = None
        self.file_ops: Optional["FileOperations"] = None
        self.tool_manager: Optional["ToolManager"] = None
        self.packager_registry: Optional["PackagerRegistry"] = None
        self.config: Optional["ConfigManager"] = None
        self.env_manager: Optional["EnvironmentManager"] = None
        self.cache_manager: Optional["CacheManager"] = None

        # Standard build directories
        self.temp_dir: Optional[Path] = None
        self.dist_dir: Path = self.project_dir / "dist"
        self.installer_dir: Path = self.project_dir / "installer"

        # Execution status & shared plugin scratchpad
        self.errors: List[Tuple[str, Exception]] = []
        self.state: Dict[str, Any] = {}
        self.exit_code: int = 0
        self.should_exit: bool = False
