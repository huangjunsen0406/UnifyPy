#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Project-scoped build metadata (.unifypy/metadata.json) and config hash cache."""

import copy
import datetime
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from unifypy.core.config import extract_platform_section
from unifypy.core.version import get_version
from unifypy.utils.macos_codesign import resolve_codesign_identity
from unifypy.utils.paths import TEMPLATES_DIR, resolve_against_project

# Runtime CLI flags that should never invalidate cached .spec / build hashes.
_VOLATILE_CONFIG_KEYS = (
    "project_dir",
    "temp_dir",
    "dist_dir",
    "installer_dir",
    "verbose",
    "quiet",
    "clean",
    "skip_exe",
    "skip_installer",
    "dry_run",
    "parallel",
    "max_workers",
    "no_rollback",
    "rollback",
    "list_rollback",
    "rollback_keep",
    "allow_auto_install",
)


class CacheManager:
    """Manage ``.unifypy/metadata.json`` (config hashes and persistent Inno AppId)."""

    def __init__(self, project_dir: str):
        self.project_dir: Path = Path(project_dir).resolve()
        self.unifypy_dir: Path = self.project_dir / ".unifypy"
        self.cache_dir: Path = self.unifypy_dir / "cache"
        self.metadata_file: Path = self.unifypy_dir / "metadata.json"
        self._ensure_directories()

    def _ensure_directories(self) -> None:
        self.unifypy_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        gitignore_path = self.unifypy_dir / ".gitignore"
        if not gitignore_path.exists():
            gitignore_path.write_text(
                "# UnifyPy metadata directory\nlogs/\n*.log\n",
                encoding="utf-8",
            )

    @staticmethod
    def _package_template_paths() -> List[Path]:
        """Return bundled template files so template edits invalidate cached hashes."""
        return [
            TEMPLATES_DIR / "setup.iss.template",
            TEMPLATES_DIR / "ChineseSimplified.isl.template",
        ]

    def calculate_config_hash(
        self, build_config: Dict[str, Any], platform: Optional[str] = None
    ) -> str:
        """Compute a deterministic SHA256 digest for *build_config* and its resources."""
        stable_config = self._strip_volatile_keys(build_config)
        hash_factors: Dict[str, Any] = {
            "unifypy_version": get_version(),
            "build_config": stable_config,
        }

        if platform:
            hash_factors["platform"] = platform
            hash_factors["platform_config"] = extract_platform_section(
                build_config, platform
            )
            if platform == "macos":
                hash_factors["macos_codesign_identity"] = resolve_codesign_identity(
                    build_config
                )

        resource_hashes = self._hash_referenced_resources(build_config, platform)
        if resource_hashes:
            hash_factors["resource_files"] = resource_hashes

        template_stats = self._collect_template_stats()
        if template_stats:
            hash_factors["templates"] = template_stats

        serialized = json.dumps(hash_factors, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def _strip_volatile_keys(self, build_config: Dict[str, Any]) -> Dict[str, Any]:
        filtered = copy.deepcopy(build_config)
        for key in _VOLATILE_CONFIG_KEYS:
            filtered.pop(key, None)
        return filtered

    def _collect_template_stats(self) -> Dict[str, Dict[str, float]]:
        stats: Dict[str, Dict[str, float]] = {}
        for template_path in self._package_template_paths():
            if not template_path.exists():
                continue
            try:
                file_stat = template_path.stat()
                stats[str(template_path)] = {
                    "mtime": file_stat.st_mtime,
                    "size": file_stat.st_size,
                }
            except OSError:
                continue
        return stats

    def _hash_referenced_resources(
        self, build_config: Dict[str, Any], platform: Optional[str] = None
    ) -> Dict[str, str]:
        candidates: List[Optional[str]] = [
            build_config.get("icon"),
            build_config.get("license"),
        ]

        platform_cfg = (
            extract_platform_section(build_config, platform) if platform else {}
        )
        if platform == "windows":
            inno_opts = platform_cfg.get("inno_setup", {})
            candidates.extend([inno_opts.get("setup_icon"), inno_opts.get("license_file")])
        elif platform == "macos":
            macos_py = (
                platform_cfg.get("pyinstaller")
                if isinstance(platform_cfg.get("pyinstaller"), dict)
                else {}
            )
            merged_py = (
                build_config.get("pyinstaller")
                if isinstance(build_config.get("pyinstaller"), dict)
                else {}
            )
            candidates.extend(
                [
                    platform_cfg.get("icon"),
                    platform_cfg.get("info_plist"),
                    macos_py.get("osx_entitlements_file"),
                    merged_py.get("osx_entitlements_file"),
                    build_config.get("osx_entitlements_file"),
                ]
            )
        elif platform == "linux":
            for fmt in ("deb", "rpm", "appimage"):
                candidates.append(platform_cfg.get(fmt, {}).get("icon"))

        digests: Dict[str, str] = {}
        for resource_path in candidates:
            if not resource_path or not isinstance(resource_path, str):
                continue
            resolved_path = resolve_against_project(resource_path, self.project_dir)
            if not resolved_path.is_file():
                continue
            try:
                digests[resource_path] = self._md5_file(str(resolved_path))
            except OSError:
                continue
        return digests

    @staticmethod
    def _md5_file(file_path: str) -> str:
        digest = hashlib.md5()
        with open(file_path, "rb") as handle:
            for chunk in iter(lambda: handle.read(8192), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def load_metadata(self) -> Dict[str, Any]:
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, "r", encoding="utf-8") as handle:
                    return json.load(handle)
            except (OSError, json.JSONDecodeError):
                pass

        return {
            "version": get_version(),
            "created": None,
            "app_id": None,
            "config_hash": None,
            "platform_hashes": {},
        }

    def save_metadata(self, metadata: Dict[str, Any]) -> None:
        self.metadata_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.metadata_file, "w", encoding="utf-8") as handle:
            json.dump(metadata, handle, indent=2, ensure_ascii=False)

    def load_cached_hash(self, platform: Optional[str] = None) -> Optional[str]:
        metadata = self.load_metadata()
        if platform:
            return metadata.get("platform_hashes", {}).get(platform)
        return metadata.get("config_hash")

    def save_config_hash(
        self, config_hash: str, platform: Optional[str] = None
    ) -> None:
        metadata = self.load_metadata()
        if platform:
            metadata.setdefault("platform_hashes", {})[platform] = config_hash
        else:
            metadata["config_hash"] = config_hash
        metadata["last_updated"] = datetime.datetime.now().isoformat()
        self.save_metadata(metadata)

    def has_config_changed(
        self, build_config: Dict[str, Any], platform: Optional[str] = None
    ) -> bool:
        """Return True when *build_config* differs from the stored metadata hash."""
        current_hash = self.calculate_config_hash(build_config, platform)
        return current_hash != self.load_cached_hash(platform)

    # Backward-compatible alias
    should_regenerate_config = has_config_changed

    def get_or_generate_app_id(self, build_config: Dict[str, Any]) -> str:
        """Return persistent Windows Inno Setup AppId stored in ``.unifypy/metadata.json``."""
        configured_id = (
            extract_platform_section(build_config, "windows")
            .get("inno_setup", {})
            .get("app_id")
        )
        metadata = self.load_metadata()

        if configured_id:
            if metadata.get("app_id") != configured_id:
                metadata["app_id"] = configured_id
                self.save_metadata(metadata)
            return configured_id

        if metadata.get("app_id"):
            return metadata["app_id"]

        app_name = build_config.get("name", "MyApp")
        generated_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, app_name)).upper()
        metadata["app_id"] = generated_id
        if not metadata.get("created"):
            metadata["created"] = datetime.datetime.now().isoformat()
        self.save_metadata(metadata)
        return generated_id
