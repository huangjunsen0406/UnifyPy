#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for cleaned interactive wizard, project scanner, and macOS permission key alignment."""

import json

from unifypy.cli.interactive.config_definitions import MACOS_PERMISSIONS
from unifypy.cli.interactive.project_scanner import ProjectScanner
from unifypy.cli.interactive.wizard import InteractiveWizard
from unifypy.core.config import ConfigManager
from unifypy.core.macos_permissions import CONFIG_TO_PLIST_MAPPING


def test_wizard_macos_permission_keys_align_with_plist_mapping():
    wizard_keys = {f"{key}_usage_description" for key in MACOS_PERMISSIONS}
    assert wizard_keys <= set(CONFIG_TO_PLIST_MAPPING)


def test_project_scanner_recommends_assets_and_excludes_caches(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "logo.png").write_bytes(b"pngdata")
    (tmp_path / "custom_mod").mkdir()
    (tmp_path / "custom_mod" / "a.py").write_text("x=1\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / ".unifypy").mkdir()

    scanned = ProjectScanner.scan_directories(tmp_path)
    by_name = {item["value"]: item for item in scanned}

    assert "assets" in by_name
    assert by_name["assets"]["checked"] is True
    assert "custom_mod" in by_name
    assert by_name["custom_mod"]["checked"] is False
    assert ".venv" not in by_name
    assert "__pycache__" not in by_name
    assert ".unifypy" not in by_name


def test_wizard_generates_schema_valid_config_across_platforms(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "icon.png").write_bytes(b"123")

    # Force non-TTY path and feed deterministic prompt answers
    monkeypatch.setattr(
        "unifypy.cli.interactive.input_handlers.is_interactive_tty", lambda: False
    )
    monkeypatch.setattr(
        "unifypy.cli.interactive.interactive_menu.is_interactive_tty", lambda: False
    )

    answers = iter(
        [
            "",             # entry -> main.py
            "demo-app",     # name
            "演示应用",      # display_name
            "1.2.3",        # version
            "Acme",         # publisher
            "Demo tool",    # description
            "",             # icon -> assets/icon.png
            "n",            # onefile -> False
            "y",            # windowed -> True
            # macOS
            "",             # bundle_identifier
            "",             # minimum_system_version
            "",             # copyright
            # Windows
            "y",            # create_desktop_icon
            "y",            # create_start_menu_icon
            "y",            # run_after_install
            # Linux
            "demo-app",     # package
            # Save confirmation
            "y",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda *_args, **_kwargs: next(answers))

    wizard = InteractiveWizard(str(tmp_path))
    # Force all 3 platforms in multi-select menu
    monkeypatch.setattr(
        wizard,
        "_select_target_platforms",
        lambda: setattr(wizard, "selected_platforms", ["macos", "windows", "linux"]),
    )

    saved_path = wizard.run()
    assert saved_path == tmp_path / "build.json"
    data = json.loads(saved_path.read_text(encoding="utf-8"))

    # Verify bug fixes in generated keys
    inno_cfg = data["platforms"]["windows"]["inno_setup"]
    assert "run_after_install" in inno_cfg
    assert "allow_run_after_install" not in inno_cfg

    deb_cfg = data["platforms"]["linux"]["deb"]
    assert deb_cfg["create_desktop_file"] is True
    assert deb_cfg["categories"] == "Utility;"

    # ConfigManager loads and validates generated build.json cleanly
    cm = ConfigManager(config_path=str(saved_path), args={"project_dir": str(tmp_path)})
    assert cm.get("name") == "demo-app"
    assert cm.get("pyinstaller.add_data") == ["assets:assets"]
