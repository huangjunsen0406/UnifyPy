#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for shared path, asset location, and formatting utilities."""

from unifypy.utils.paths import (
    CREATE_DMG_SCRIPT,
    PACKAGE_ROOT,
    SCHEMAS_DIR,
    TEMPLATES_DIR,
    calculate_path_size,
    format_bytes,
    format_duration,
    split_source_dest,
)


def test_package_asset_constants_exist():
    assert PACKAGE_ROOT.is_dir()
    assert (TEMPLATES_DIR / "setup.iss.template").is_file()
    assert (SCHEMAS_DIR / "build.schema.json").is_file()
    assert CREATE_DMG_SCRIPT.is_file()


def test_split_source_dest_unix_and_windows():
    assert split_source_dest("assets:assets", platform="linux") == (
        "assets",
        "assets",
        ":",
    )
    assert split_source_dest("assets;assets", platform="windows") == (
        "assets",
        "assets",
        ";",
    )
    assert split_source_dest(r"C:\proj\assets:assets", platform="windows") == (
        r"C:\proj\assets",
        "assets",
        ":",
    )
    assert split_source_dest(r"C:\proj\assets;assets", platform="windows") == (
        r"C:\proj\assets",
        "assets",
        ";",
    )
    # Single Windows drive path must not split on drive colon
    assert split_source_dest(r"C:\proj\assets", platform="windows") == (
        r"C:\proj\assets",
        None,
        None,
    )
    assert split_source_dest("plain_dir", platform="macos") == (
        "plain_dir",
        None,
        None,
    )


def test_format_bytes_and_duration(tmp_path):
    assert format_bytes(512) == "512.0 B"
    assert format_bytes(2048) == "2.0 KB"
    assert format_duration(0.25) == "250ms"
    assert format_duration(12.34) == "12.3s"
    assert format_duration(125.0) == "2m5.0s"

    sub = tmp_path / "bundle"
    sub.mkdir()
    (sub / "a.bin").write_bytes(b"x" * 100)
    (sub / "b.bin").write_bytes(b"y" * 150)
    assert calculate_path_size(sub) == 250
