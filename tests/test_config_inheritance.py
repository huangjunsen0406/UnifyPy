#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for top-level shared config inheritance and per-OS / per-format override precedence."""

import json
from pathlib import Path
from unittest.mock import patch

from unifypy.core.config import ConfigManager, extract_platform_section
from unifypy.platforms.linux.appimage_packager import AppImagePackager
from unifypy.platforms.linux.deb_packager import DEBPackager
from unifypy.platforms.linux.rpm_packager import RPMPackager
from unifypy.platforms.macos.dmg_packager import DMGPackager
from unifypy.platforms.windows.iss_builder import generate_iss_script


def _write_project(tmp_path: Path, config_data: dict) -> Path:
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    assets = tmp_path / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "icon.ico").write_bytes(b"\x00\x00\x01\x00")
    (assets / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    cfg_path = tmp_path / "build.json"
    cfg_path.write_text(json.dumps(config_data), encoding="utf-8")
    return cfg_path


def test_top_level_os_sections_match_platforms_wrapper(tmp_path):
    flat_cfg = {
        "name": "DemoApp",
        "version": "1.2.0",
        "entry": "main.py",
        "description": "Shared description",
        "pyinstaller": {"onefile": False, "add_data": ["assets:assets"]},
        "windows": {"pyinstaller": {"contents_directory": "."}, "inno_setup": {"run_after_install": True}},
        "macos": {"bundle_identifier": "com.demo.app"},
        "linux": {"deb": {"depends": ["libgtk-3-0"]}},
    }
    cfg_path = _write_project(tmp_path, flat_cfg)

    with patch("unifypy.core.config.normalize_platform", return_value="windows"):
        cm_win = ConfigManager(config_path=str(cfg_path), args={"project_dir": str(tmp_path)})
        py_win = cm_win.get_pyinstaller_config()
        assert py_win["onefile"] is False
        assert py_win["contents_directory"] == "."
        assert py_win["add_data"] == ["assets:assets"]
        assert cm_win.get_platform_installer_config("inno_setup")["run_after_install"] is True

    with patch("unifypy.core.config.normalize_platform", return_value="macos"):
        cm_mac = ConfigManager(config_path=str(cfg_path), args={"project_dir": str(tmp_path)})
        py_mac = cm_mac.get_pyinstaller_config()
        assert "contents_directory" not in py_mac
        assert py_mac["osx_bundle_identifier"] == "com.demo.app"


def test_os_section_override_replaces_inherited_top_level_only_on_that_os(tmp_path):
    cfg = {
        "name": "DemoApp",
        "version": "1.0.0",
        "description": "Global description",
        "entry": "main.py",
        "icon": "assets/icon.png",
        "pyinstaller": {"onefile": False, "hidden_import": ["requests"]},
        "windows": {
            "version": "1.0.0.1",
            "icon": "assets/icon.ico",
            "pyinstaller": {"onefile": True, "hidden_import": ["win32api"]},
        },
        "linux": {},
    }
    cfg_path = _write_project(tmp_path, cfg)

    with patch("unifypy.core.config.normalize_platform", return_value="windows"):
        cm_win = ConfigManager(config_path=str(cfg_path), args={"project_dir": str(tmp_path)})
        assert cm_win.get("version") == "1.0.0.1"
        assert cm_win.get("icon") == "assets/icon.ico"
        assert cm_win.get_pyinstaller_config()["onefile"] is True
        assert cm_win.get_pyinstaller_config()["hidden_import"] == ["win32api"]
        assert cm_win._find_unexpected_duplicate_keys() == []

    with patch("unifypy.core.config.normalize_platform", return_value="linux"):
        cm_lin = ConfigManager(config_path=str(cfg_path), args={"project_dir": str(tmp_path)})
        assert cm_lin.get("version") == "1.0.0"
        assert cm_lin.get("icon") == "assets/icon.png"
        assert cm_lin.get_pyinstaller_config()["onefile"] is False
        assert cm_lin.get_pyinstaller_config()["hidden_import"] == ["requests"]


def test_windows_inno_setup_inherits_top_level_and_respects_explicit_override(tmp_path):
    cfg = {
        "name": "DemoApp",
        "display_name": "演示应用",
        "version": "2.0.0",
        "publisher": "Demo Org",
        "url": "https://example.org",
        "entry": "main.py",
        "icon": "assets/icon.ico",
        "license": "LICENSE",
        "windows": {"inno_setup": {"create_desktop_icon": True}},
    }
    cfg_path = _write_project(tmp_path, cfg)
    dist_exe = tmp_path / "DemoApp.exe"
    dist_exe.write_bytes(b"MZ")

    with patch("unifypy.core.config.normalize_platform", return_value="windows"):
        cm = ConfigManager(config_path=str(cfg_path), args={"project_dir": str(tmp_path)})
        resolved = cm.preprocess_paths(cm.merged_config)
        inno_opts = extract_platform_section(resolved, "windows").get("inno_setup", {})

        iss_inherited = generate_iss_script(
            app_config=resolved,
            format_config=inno_opts,
            source_path=dist_exe,
            output_path=tmp_path / "installer" / "setup.exe",
        )
        assert "https://example.org" in iss_inherited
        assert "LICENSE" in iss_inherited
        assert "icon.ico" in iss_inherited

        # Explicit empty strings override and disable inherited license/url
        iss_overridden = generate_iss_script(
            app_config=resolved,
            format_config={**inno_opts, "license_file": "", "app_url": "https://win.example.org"},
            source_path=dist_exe,
            output_path=tmp_path / "installer" / "setup.exe",
        )
        assert "https://win.example.org" in iss_overridden
        assert "LicenseFile=" not in iss_overridden


def test_linux_packagers_inherit_top_level_and_override_when_specified(tmp_path):
    cfg = {
        "name": "demoapp",
        "display_name": "Demo App",
        "version": "1.5.0",
        "publisher": "Demo Team <team@example.org>",
        "description": "Top-level shared summary",
        "url": "https://example.org/demo",
        "entry": "main.py",
        "license": "MIT",
        "linux": {
            "deb": {},
            "rpm": {},
            "appimage": {},
        },
    }
    cfg_path = _write_project(tmp_path, cfg)

    with patch("unifypy.core.config.normalize_platform", return_value="linux"), patch(
        "unifypy.platforms.base.normalize_platform", return_value="linux"
    ):
        cm = ConfigManager(config_path=str(cfg_path), args={"project_dir": str(tmp_path)})
        resolved = cm.preprocess_paths(cm.merged_config)

        # DEB inherits description, publisher, and url -> Homepage
        deb = DEBPackager(None, None, None, resolved, project_dir=tmp_path)
        deb_dir = tmp_path / "DEBIAN"
        deb_dir.mkdir()
        deb._write_control_file(deb_dir, deb.get_format_config("deb"))
        control = (deb_dir / "control").read_text(encoding="utf-8")
        assert "Description: Top-level shared summary" in control
        assert "Maintainer: Demo Team <team@example.org>" in control
        assert "Homepage: https://example.org/demo" in control

        # DEB explicit override replaces inherited description
        deb._write_control_file(deb_dir, {"description": "Custom DEB description"})
        assert "Description: Custom DEB description" in (deb_dir / "control").read_text(encoding="utf-8")

        # RPM inherits summary (from description), license, url, and packager without duplicate keys
        rpm = RPMPackager(None, None, None, resolved, project_dir=tmp_path)
        with patch("shutil.which", return_value="/usr/bin/rpmbuild"):
            assert rpm.validate_config("rpm") == []
        spec_path = tmp_path / "demoapp.spec"
        rpm._write_spec_file(spec_path, rpm.get_format_config("rpm"), "demoapp")
        spec_text = spec_path.read_text(encoding="utf-8")
        assert "Summary:        Top-level shared summary" in spec_text
        assert "License:        MIT" in spec_text
        assert "URL:            https://example.org/demo" in spec_text
        assert "Demo Team <team@example.org>" in spec_text

        # AppImage inherits comment from top-level description
        appimg = AppImagePackager(None, None, None, resolved, project_dir=tmp_path)
        app_dir = tmp_path / "AppDir"
        app_dir.mkdir()
        appimg._write_desktop_file(app_dir, appimg.get_format_config("appimage"))
        desktop_text = (app_dir / "demoapp.desktop").read_text(encoding="utf-8")
        assert "Comment=Top-level shared summary" in desktop_text

        # macOS DMG inherits display_name for default volname
        dmg = DMGPackager(None, None, None, resolved, project_dir=tmp_path)
        dmg_cmd = dmg._build_create_dmg_command(
            {}, tmp_path / "Demo App.app", tmp_path / "out.dmg", "create-dmg"
        )
        assert "Demo App Installer" in dmg_cmd
