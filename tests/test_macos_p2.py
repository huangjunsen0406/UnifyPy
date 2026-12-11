#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""P2 regression tests: nested codesign, macOS onefile+DMG guard, spec renderer options,
stringOrArray normalization, glob mappings, osx_bundle_identifier, and plist cleanup."""

import json
import plistlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from unifypy.core.config import ConfigManager
from unifypy.core.context import BuildContext
from unifypy.platforms.macos.post_processor import MacOSPostProcessor
from unifypy.plugins.packaging_plugin import PackagingPlugin
from unifypy.plugins.pyinstaller_plugin import PyInstallerPlugin
from unifypy.pyinstaller.config_builder import PyInstallerConfigBuilder
from unifypy.pyinstaller.spec_renderer import render_spec_file
from unifypy.utils.info_plist_updater import InfoPlistUpdater
from unifypy.utils.macos_codesign import MacOSCodeSigner


def test_nested_codesign_signs_inside_out_without_deep_flag(tmp_path):
    app_dir = tmp_path / "MyApp.app"
    helper_app = app_dir / "Contents" / "Frameworks" / "Helper.app"
    helper_app.mkdir(parents=True)
    outer_ent = tmp_path / "outer.plist"
    outer_ent.write_text("<plist/>", encoding="utf-8")
    helper_ent = tmp_path / "helper.plist"
    helper_ent.write_text("<plist/>", encoding="utf-8")

    signer = MacOSCodeSigner(verbose=False)
    signer.codesign_path = "/usr/bin/codesign"
    dev_id = "Developer ID Application: Demo (TEAM1)"

    ok_res = SimpleNamespace(returncode=0, stderr="", stdout="")
    with patch("subprocess.run", return_value=ok_res) as run_mock:
        ok = signer.sign_app_with_entitlements(
            app_dir,
            outer_ent,
            identity=dev_id,
            nested_targets=[(helper_app, helper_ent)],
        )
    assert ok is True
    assert run_mock.call_count == 2

    first_cmd = run_mock.call_args_list[0][0][0]
    second_cmd = run_mock.call_args_list[1][0][0]
    assert first_cmd[-1] == str(helper_app)
    assert "--deep" not in first_cmd
    assert first_cmd[first_cmd.index("--entitlements") + 1] == str(helper_ent)

    assert second_cmd[-1] == str(app_dir)
    assert "--deep" not in second_cmd
    assert second_cmd[second_cmd.index("--entitlements") + 1] == str(outer_ent)


def test_post_processor_rejects_nested_codesign_path_escape(tmp_path):
    app_dir = tmp_path / "dist" / "MyApp.app"
    app_dir.mkdir(parents=True)
    cfg = SimpleNamespace(
        get_platform_config=lambda p: {"nested_codesign": [{"path": "../../outside.app"}]},
        raw_config={},
    )
    with pytest.raises(ValueError, match="nested_codesign"):
        MacOSPostProcessor._resolve_nested_codesign_targets(app_dir, tmp_path, cfg)


def test_macos_onefile_with_dmg_is_rejected_early(tmp_path):
    args = SimpleNamespace(
        project_dir=str(tmp_path),
        skip_installer=False,
        format=None,
    )
    ctx = BuildContext(args)
    ctx.config = SimpleNamespace(
        current_platform="macos",
        get_platform_config=lambda p: {"formats": ["dmg"]},
        get_pyinstaller_config=lambda: {"onefile": True},
        merged_config={},
        preprocess_paths=lambda cfg: cfg,
    )
    ctx.progress = MagicMock()
    ctx.packager_registry = SimpleNamespace(is_format_supported=lambda p, f: f == "dmg")

    with pytest.raises(ValueError, match="onefile"):
        PyInstallerPlugin._validate_macos_onefile_combo(ctx, True)

    with pytest.raises(ValueError, match="onefile"):
        PackagingPlugin(ctx).generate_installers(ctx)

    # With --skip-installer, onefile on macOS is allowed by PyInstallerPlugin guard.
    ctx.args.skip_installer = True
    PyInstallerPlugin._validate_macos_onefile_combo(ctx, True)


def test_spec_renderer_supports_collect_options_optimize_and_hooks(tmp_path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "extra_hooks").mkdir()
    spec_cfg = {
        "name": "Demo",
        "onefile": False,
        "collect_submodules": "pkg_sub",
        "collect_data": ["pkg_data"],
        "collect_binaries": ["pkg_bin"],
        "collect_all": ["pkg_all"],
        "copy_metadata": ["pkg_meta"],
        "recursive_copy_metadata": ["pkg_rec_meta"],
        "optimize": 2,
        "hooks": str(tmp_path / "extra_hooks"),
    }
    spec_text = render_spec_file(
        spec_cfg, str(tmp_path / "main.py"), current_platform="macos", project_dir=tmp_path
    )
    # Must be syntactically valid Python
    compile(spec_text, "demo.spec", "exec")

    assert "collect_submodules(_pkg)" in spec_text
    assert "collect_data_files(_pkg)" in spec_text
    assert "collect_dynamic_libs(_pkg)" in spec_text
    assert "collect_all(_pkg)" in spec_text
    assert "copy_metadata(_pkg)" in spec_text
    assert "copy_metadata(_pkg, recursive=True)" in spec_text
    assert "optimize=2," in spec_text
    assert "hookspath=['extra_hooks']," in spec_text


def test_pyinstaller_command_forwards_execution_options():
    cmd = PyInstallerPlugin.build_pyinstaller_command(
        Path("Demo.spec"),
        {
            "clean": True,
            "distpath": "out/dist",
            "workpath": "out/build",
            "upx_dir": "/opt/upx",
            "log_level": "WARN",
        },
    )
    assert cmd[:2] == ["pyinstaller", "-y"]
    assert "--clean" in cmd
    assert cmd[cmd.index("--distpath") + 1] == "out/dist"
    assert cmd[cmd.index("--workpath") + 1] == "out/build"
    assert cmd[cmd.index("--upx-dir") + 1] == "/opt/upx"
    assert cmd[cmd.index("--log-level") + 1] == "WARN"
    assert cmd[-1] == "Demo.spec"


def test_string_or_array_options_normalize_identically(tmp_path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("hi\n", encoding="utf-8")
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks" / "rt.py").write_text("", encoding="utf-8")

    spec_str = render_spec_file(
        {
            "name": "Demo",
            "add_data": "README.md:.",
            "hidden_import": "pkg.plugin",
            "exclude_module": "tkinter",
            "runtime_hook": "hooks/rt.py",
            "additional_hooks_dir": "hooks",
            "pathex": ".",
        },
        "main.py",
        current_platform="macos",
        project_dir=tmp_path,
    )
    spec_list = render_spec_file(
        {
            "name": "Demo",
            "add_data": ["README.md:."],
            "hidden_import": ["pkg.plugin"],
            "exclude_module": ["tkinter"],
            "runtime_hook": ["hooks/rt.py"],
            "additional_hooks_dir": ["hooks"],
            "pathex": ["."],
        },
        "main.py",
        current_platform="macos",
        project_dir=tmp_path,
    )
    assert spec_str == spec_list
    assert "datas=[('README.md', '.')]" in spec_str
    assert "hiddenimports=['pkg.plugin']" in spec_str
    assert "runtime_hooks=['hooks/rt.py']" in spec_str
    assert "hookspath=['hooks']" in spec_str

    # Also verify ConfigManager.get_pyinstaller_config normalizes stringOrArray.
    cfg_path = tmp_path / "build.json"
    cfg_path.write_text(
        json.dumps(
            {
                "name": "Demo",
                "entry": "main.py",
                "pyinstaller": {"hidden_import": "pkg.plugin", "add_data": "README.md:."},
            }
        ),
        encoding="utf-8",
    )
    cm = ConfigManager(str(cfg_path), {"project_dir": str(tmp_path)})
    py_cfg = cm.get_pyinstaller_config()
    assert py_cfg["hidden_import"] == ["pkg.plugin"]
    assert py_cfg["add_data"] == ["README.md:."]


def test_glob_patterns_in_add_binary_and_add_data_are_preserved(tmp_path):
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    (vendor / "libfoo.dylib").write_bytes(b"dylib")
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")

    warnings = []
    spec_text = render_spec_file(
        {
            "name": "Demo",
            "add_binary": ["vendor/*.dylib:.", "vendor/*.missing:."],
        },
        "main.py",
        current_platform="macos",
        project_dir=tmp_path,
        on_warning=warnings.append,
    )
    assert "binaries=[('vendor/*.dylib', '.')]" in spec_text
    assert any("vendor/*.missing" in w for w in warnings)

    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=tmp_path)
    cmd = builder.build_command({"add_binary": ["vendor/*.dylib:."]}, "main.py")
    assert "vendor/*.dylib:." in cmd


def test_osx_bundle_identifier_fallback_and_no_sandbox_key_in_info_plist(tmp_path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")

    spec_fallback = render_spec_file(
        {
            "name": "Demo",
            "onefile": False,
            "osx_bundle_identifier": "com.acme.demo",
            "platforms": {"macos": {"sandboxed": True}},
        },
        "main.py",
        current_platform="macos",
        project_dir=tmp_path,
    )
    assert "bundle_identifier='com.acme.demo'" in spec_fallback
    assert "'CFBundleIdentifier': 'com.acme.demo'" in spec_fallback
    # Entitlement key must NOT be written into Info.plist!
    assert "com.apple.security.app-sandbox" not in spec_fallback

    spec_override = render_spec_file(
        {
            "name": "Demo",
            "onefile": False,
            "osx_bundle_identifier": "com.acme.fallback",
            "platforms": {"macos": {"bundle_identifier": "com.acme.primary"}},
        },
        "main.py",
        current_platform="macos",
        project_dir=tmp_path,
    )
    assert "bundle_identifier='com.acme.primary'" in spec_override


def test_info_plist_updater_omits_ios_audio_keys_on_macos(tmp_path):
    app_dir = tmp_path / "Demo.app"
    plist_path = app_dir / "Contents" / "Info.plist"
    plist_path.parent.mkdir(parents=True)
    with open(plist_path, "wb") as handle:
        plistlib.dump({"CFBundleName": "Demo"}, handle)

    updater = InfoPlistUpdater()
    ok = updater.update_app_info_plist(
        app_dir,
        {
            "microphone_usage_description": "Need microphone for voice",
            "audio_usage_description": "Need audio",
        },
    )
    assert ok is True

    with open(plist_path, "rb") as handle:
        updated = plistlib.load(handle)
    assert updated["NSMicrophoneUsageDescription"] == "Need microphone for voice"
    assert "UIBackgroundModes" not in updated
    assert "AVAudioSessionCategoryPlayAndRecord" not in updated
