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
