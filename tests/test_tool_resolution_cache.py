#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for ToolManager single-probe memoization and shared CacheManager injection."""

from unittest.mock import MagicMock, patch

from unifypy.platforms.macos.dmg_packager import DMGPackager
from unifypy.utils.cache_manager import CacheManager
from unifypy.utils.tool_manager import ToolManager


def test_resolve_tool_path_memoizes_probe(tmp_path):
    fake_bin = tmp_path / "dpkg-deb"
    fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_bin.chmod(0o755)

    tm = ToolManager(tools_dir=str(tmp_path / "tools"), allow_auto_install=False)
    with patch("unifypy.utils.tool_manager.shutil.which", return_value=str(fake_bin)) as mock_which:
        first = tm.resolve_tool_path("dpkg-deb")
        second = tm.resolve_tool_path("dpkg-deb")
        available = tm.check_tool_available("dpkg-deb")

    assert first == str(fake_bin)
    assert second == str(fake_bin)
    assert available is True
    assert mock_which.call_count == 1


def test_inno_setup_configured_path_takes_precedence(tmp_path):
    custom_iscc = tmp_path / "ISCC.exe"
    custom_iscc.write_bytes(b"MZ")

    tm = ToolManager(tools_dir=str(tmp_path / "tools"), allow_auto_install=False)
    resolved = tm.resolve_tool_path(
        "inno-setup", {"inno_setup_path": str(custom_iscc)}
    )
    assert resolved == str(custom_iscc)


def test_shared_cache_manager_injected_into_tool_manager_and_packager(tmp_path):
    shared_cache = CacheManager(str(tmp_path))
    tm = ToolManager(
        tools_dir=str(tmp_path / "tools"),
        allow_auto_install=False,
        project_dir=str(tmp_path),
        cache_manager=shared_cache,
    )
    packager = DMGPackager(
        progress_manager=MagicMock(),
        runner=MagicMock(),
        tool_manager=tm,
        config={"name": "App", "version": "1.0.0"},
        project_dir=tmp_path,
        cache_manager=shared_cache,
    )

    assert tm.cache_manager is shared_cache
    assert packager.get_cache_manager() is shared_cache
