#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for CLI boolean override flags, PNG->ICO conversion, and repository example JSON configs."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from unifypy.cli.argument_parser import ArgumentParser
from unifypy.core.config import ConfigManager
from unifypy.pyinstaller.spec_renderer import render_spec_file
from unifypy.utils.icon_converter import IconConverter

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_cli_onedir_and_console_override_file_config(tmp_path):
    (tmp_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    cfg_file = tmp_path / "build.json"
    cfg_file.write_text(
        json.dumps(
            {
                "name": "App",
                "entry": "main.py",
                "pyinstaller": {"onefile": True, "windowed": True},
            }
        ),
        encoding="utf-8",
    )

    with patch.object(
        sys,
        "argv",
        ["unifypy", str(tmp_path), "--config", "build.json", "--onedir", "--console"],
    ):
        args = ArgumentParser.parse_arguments()

    cm = ConfigManager(config_path=args.config, args=vars(args))
    py_cfg = cm.get_pyinstaller_config()
    assert py_cfg["onefile"] is False
    assert py_cfg["windowed"] is False
    assert py_cfg["console"] is True

    spec_text = render_spec_file(py_cfg, "main.py", current_platform="windows")
    assert "console=True" in spec_text
    assert "COLLECT(" in spec_text


def test_png_to_ico_conversion_via_pillow(tmp_path):
    pil_image = pytest.importorskip("PIL.Image")
    png_path = tmp_path / "icon.png"
    img = pil_image.new("RGBA", (128, 128), color=(30, 144, 255, 255))
    img.save(png_path, format="PNG")

    converter = IconConverter(verbose=False)
    out = converter.ensure_icon_format("icon.png", "ico", tmp_path)
    assert out is not None
    assert Path(out).suffix == ".ico"
    assert Path(out).is_file()
    assert Path(out).stat().st_size > 0


@pytest.mark.parametrize("filename", ["build.json", "build_comprehensive.json"])
def test_repository_example_configs_are_valid_json_and_match_schema(filename):
    path = REPO_ROOT / filename
    assert path.is_file()
    raw_data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(raw_data, dict)
    assert raw_data.get("name")
    assert raw_data.get("entry")

    try:
        from jsonschema import Draft7Validator
    except ImportError:
        return

    schema_path = REPO_ROOT / "unifypy" / "schemas" / "build.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = list(Draft7Validator(schema).iter_errors(raw_data))
    assert not errors, f"{filename} failed schema validation: {errors}"


def test_spec_renderer_normalizes_in_project_paths_to_relative(tmp_path):
    project_dir = tmp_path / "myapp"
    assets_dir = project_dir / "assets"
    hooks_dir = project_dir / "hooks"
    assets_dir.mkdir(parents=True)
    hooks_dir.mkdir(parents=True)
    (project_dir / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (project_dir / "entitlements.plist").write_text("<plist/>", encoding="utf-8")
    (assets_dir / "icon.icns").write_bytes(b"icns")
    (hooks_dir / "rt.py").write_text("", encoding="utf-8")

    external_version = tmp_path / "external_version.txt"
    external_version.write_text("1.0", encoding="utf-8")

    spec_cfg = {
        "name": "MyApp",
        "onefile": False,
        "windowed": True,
        "icon": str(assets_dir / "icon.icns"),
        "osx_entitlements_file": str(project_dir / "entitlements.plist"),
        "add_data": [f"{assets_dir}:assets"],
        "runtime_hook": [str(hooks_dir / "rt.py")],
        "additional_hooks_dir": [str(hooks_dir)],
        "version_file": str(external_version),
    }

    spec_text = render_spec_file(
        spec_cfg,
        str(project_dir / "main.py"),
        current_platform="macos",
        project_dir=project_dir,
    )

    # In-project paths must be clean POSIX relative paths (no host prefix leaked)
    assert str(project_dir) not in spec_text
    assert "['main.py']" in spec_text
    assert "entitlements_file='entitlements.plist'" in spec_text
    assert "icon='assets/icon.icns'" in spec_text
    assert "datas=[('assets', 'assets')]" in spec_text
    assert "runtime_hooks=['hooks/rt.py']" in spec_text
    assert "hookspath=['hooks']" in spec_text
    # Out-of-project paths safely remain absolute
    assert f"version={str(external_version)!r}" in spec_text


def test_clean_flag_forces_spec_regeneration_even_when_hash_matches(tmp_path):
    from types import SimpleNamespace
    from unifypy.plugins.pyinstaller_plugin import PyInstallerPlugin
    from unifypy.pyinstaller.config_builder import PyInstallerConfigBuilder

    (tmp_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    spec_file = tmp_path / "App.spec"
    spec_file.write_text("# STALE SPEC\n", encoding="utf-8")

    class _MatchingCache:
        def calculate_config_hash(self, cfg, platform):
            return "same-hash"

        def load_cached_hash(self, platform):
            return "same-hash"

        def save_config_hash(self, h, platform):
            self.saved = h

    cm = ConfigManager(
        config_path=None,
        args={"project_dir": str(tmp_path), "name": "App", "entry": "main.py"},
    )
    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=tmp_path)
    plugin = PyInstallerPlugin(context=None)

    # Without --clean, existing spec with matching hash is reused
    ctx_reuse = SimpleNamespace(
        config=cm,
        project_dir=tmp_path,
        cache_manager=_MatchingCache(),
        args=SimpleNamespace(clean=False),
        progress=None,
    )
    plugin._ensure_spec_file(ctx_reuse, builder)
    assert spec_file.read_text(encoding="utf-8") == "# STALE SPEC\n"

    # With --clean, spec must be regenerated fresh
    ctx_clean = SimpleNamespace(
        config=cm,
        project_dir=tmp_path,
        cache_manager=_MatchingCache(),
        args=SimpleNamespace(clean=True),
        progress=None,
    )
    plugin._ensure_spec_file(ctx_clean, builder)
    regenerated = spec_file.read_text(encoding="utf-8")
    assert regenerated != "# STALE SPEC\n"
    assert "['main.py']" in regenerated
