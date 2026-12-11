#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""P0 regression tests for macOS signing, entitlements resolution, regeneration, and caching."""

import json
import plistlib
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from unifypy.core.config import ConfigManager
from unifypy.platforms.macos.dmg_packager import DMGPackager
from unifypy.platforms.macos.post_processor import MacOSPostProcessor
from unifypy.plugins.pyinstaller_plugin import PyInstallerPlugin
from unifypy.pyinstaller.config_builder import PyInstallerConfigBuilder
from unifypy.utils.cache_manager import CacheManager
from unifypy.utils.entitlements_generator import EntitlementsGenerator


def _load_plist(path):
    with open(path, "rb") as handle:
        return plistlib.load(handle)


def test_entitlements_generator_runtime_defaults_and_opt_out():
    gen = EntitlementsGenerator()

    # Non-sandboxed production: disables library validation by default, no debug keys.
    prod_xml = gen.generate_entitlements({}, development=False)
    prod_data = plistlib.loads(prod_xml.encode("utf-8"))
    assert prod_data["com.apple.security.app-sandbox"] is False
    assert prod_data["com.apple.security.cs.disable-library-validation"] is True
    assert "com.apple.security.get-task-allow" not in prod_data
    assert "com.apple.security.cs.allow-jit" not in prod_data

    # Strict Developer ID opt-out: disable_library_validation=False omits the exception.
    strict_xml = gen.generate_entitlements(
        {"disable_library_validation": False}, development=False
    )
    strict_data = plistlib.loads(strict_xml.encode("utf-8"))
    assert "com.apple.security.cs.disable-library-validation" not in strict_data

    # Sandboxed production: does not disable library validation by default.
    sandbox_xml = gen.generate_entitlements({"sandboxed": True}, development=False)
    sandbox_data = plistlib.loads(sandbox_xml.encode("utf-8"))
    assert sandbox_data["com.apple.security.app-sandbox"] is True
    assert "com.apple.security.cs.disable-library-validation" not in sandbox_data

    # Explicit runtime exceptions work in production without get-task-allow.
    jit_xml = gen.generate_entitlements(
        {"allow_jit": True, "allow_unsigned_executable_memory": True},
        development=False,
    )
    jit_data = plistlib.loads(jit_xml.encode("utf-8"))
    assert jit_data["com.apple.security.cs.allow-jit"] is True
    assert jit_data["com.apple.security.cs.allow-unsigned-executable-memory"] is True
    assert "com.apple.security.get-task-allow" not in jit_data


def test_explicit_entitlements_regenerated_when_missing_and_preferred_over_root(
    tmp_path, monkeypatch
):
    other_cwd = tmp_path / "elsewhere"
    other_cwd.mkdir()
    monkeypatch.chdir(other_cwd)

    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    # Root entitlements exists, but explicit config must take precedence!
    root_plist = project_dir / "entitlements.plist"
    root_plist.write_bytes(plistlib.dumps({"com.apple.security.network.client": True}))

    messages = []
    builder = PyInstallerConfigBuilder(
        current_platform="macos",
        progress_callback=lambda msg, level: messages.append((level, msg)),
        project_dir=project_dir,
    )

    cfg = {
        "platforms": {
            "macos": {
                "pyinstaller": {"osx_entitlements_file": "signing/custom.plist"},
            }
        }
    }
    # Configured path does not exist yet -> must warn and regenerate even without privacy keys.
    resolved = builder.generate_entitlements_if_needed(cfg, project_dir, development=False)
    expected = project_dir / "signing" / "custom.plist"
    assert resolved == str(expected)
    assert expected.is_file()
    assert any(level == "warning" and "不存在" in msg for level, msg in messages)
    data = _load_plist(expected)
    assert data["com.apple.security.cs.disable-library-validation"] is True

    # Now modify the explicit file to a custom user plist and ensure it is reused (resolved via project_dir).
    expected.write_bytes(plistlib.dumps({"com.example.custom": True}))
    resolved_again = builder.generate_entitlements_if_needed(
        cfg, project_dir, development=False
    )
    assert resolved_again == str(expected)
    assert _load_plist(expected) == {"com.example.custom": True}


def test_corrupt_explicit_entitlements_raises_value_error(tmp_path):
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    bad_plist = project_dir / "custom.plist"
    bad_plist.write_text("not-valid-xml", encoding="utf-8")

    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=project_dir)
    cfg = {"pyinstaller": {"osx_entitlements_file": "custom.plist"}}
    with pytest.raises(ValueError, match="entitlements.plist"):
        builder.generate_entitlements_if_needed(cfg, project_dir, development=False)


def test_auto_generated_entitlements_lives_in_build_dir_and_clears_dev_keys(tmp_path):
    project_dir = tmp_path / "proj"
    project_dir.mkdir()

    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=project_dir)
    cfg = {
        "platforms": {
            "macos": {"microphone_usage_description": "Need microphone for voice chat"}
        }
    }

    dev_path = builder.generate_entitlements_if_needed(cfg, project_dir, development=True)
    expected = project_dir / "build" / "entitlements.plist"
    assert dev_path == str(expected)
    assert not (project_dir / "entitlements.plist").exists()
    assert _load_plist(expected)["com.apple.security.get-task-allow"] is True

    # Switching back to production must rebuild and strip get-task-allow!
    prod_path = builder.generate_entitlements_if_needed(cfg, project_dir, development=False)
    assert prod_path == str(expected)
    prod_data = _load_plist(expected)
    assert "com.apple.security.get-task-allow" not in prod_data
    assert prod_data["com.apple.security.cs.disable-library-validation"] is True
    assert prod_data["com.apple.security.device.audio-input"] is True


def test_needs_entitlements_triggers_for_print_access_and_developer_id(tmp_path, monkeypatch):
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)

    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=project_dir)

    p1 = builder.generate_entitlements_if_needed(
        {"platforms": {"macos": {"print_access": True}}}, project_dir, development=False
    )
    assert p1 == str(project_dir / "build" / "entitlements.plist")
    assert _load_plist(p1)["com.apple.security.print"] is True

    p2 = builder.generate_entitlements_if_needed(
        {
            "platforms": {
                "macos": {"codesign_identity": "Developer ID Application: Demo (TEAM1)"}
            }
        },
        project_dir,
        development=False,
    )
    assert p2 == str(project_dir / "build" / "entitlements.plist")
    assert _load_plist(p2)["com.apple.security.cs.disable-library-validation"] is True


def test_post_processor_uses_explicit_entitlements_and_fails_on_sign_or_verify_error(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    project_dir = tmp_path / "proj"
    (project_dir / "signing").mkdir(parents=True)
    custom_plist = project_dir / "signing" / "custom.plist"
    custom_plist.write_bytes(plistlib.dumps({"com.apple.security.network.client": True}))
    # Also create a root entitlements.plist to ensure explicit config wins.
    (project_dir / "entitlements.plist").write_bytes(
        plistlib.dumps({"com.apple.security.app-sandbox": True})
    )

    dist_dir = project_dir / "dist"
    app_dir = dist_dir / "Demo.app"
    (app_dir / "Contents" / "Resources").mkdir(parents=True)

    cfg = SimpleNamespace(
        get=lambda key, default=None: None,
        merged_config={"pyinstaller": {"osx_entitlements_file": "signing/custom.plist"}},
        raw_config={},
    )

    signer = MagicMock()
    signer.check_codesign_available.return_value = True
    signer.sign_app_with_entitlements.return_value = True
    signer.verify_app_signature.return_value = True

    processor = MacOSPostProcessor(MagicMock(), signer, MagicMock())
    with patch.object(processor, "is_macos", return_value=True), patch.object(
        processor, "_update_info_plist", return_value=True
    ):
        assert processor.process_built_app("Demo", dist_dir, cfg, project_dir) is True

    passed_entitlements = signer.sign_app_with_entitlements.call_args[0][1]
    assert passed_entitlements == custom_plist
    signer.verify_app_signature.assert_called_once_with(app_dir)

    # Signing failure must raise RuntimeError.
    signer.sign_app_with_entitlements.return_value = False
    with patch.object(processor, "is_macos", return_value=True), patch.object(
        processor, "_update_info_plist", return_value=True
    ):
        with pytest.raises(RuntimeError, match="代码签名失败"):
            processor.process_built_app("Demo", dist_dir, cfg, project_dir)

    # Verification failure must raise RuntimeError.
    signer.sign_app_with_entitlements.return_value = True
    signer.verify_app_signature.return_value = False
    with patch.object(processor, "is_macos", return_value=True), patch.object(
        processor, "_update_info_plist", return_value=True
    ):
        with pytest.raises(RuntimeError, match="校验未通过"):
            processor.process_built_app("Demo", dist_dir, cfg, project_dir)


def test_dmg_packager_returns_false_when_developer_id_signing_fails(tmp_path, monkeypatch):
    app_dir = tmp_path / "MyApp.app"
    app_dir.mkdir()
    out_dmg = tmp_path / "installer" / "MyApp.dmg"

    def fake_run(cmd, *args, **kwargs):
        out_dmg.parent.mkdir(parents=True, exist_ok=True)
        out_dmg.write_bytes(b"dmg")
        return True

    runner = MagicMock()
    runner.run_command.side_effect = fake_run
    tool_mgr = MagicMock()
    tool_mgr.ensure_tool.return_value = "create-dmg"
    progress = MagicMock()

    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    packager = DMGPackager(
        progress,
        runner,
        tool_mgr,
        {
            "name": "MyApp",
            "macos": {"codesign_identity": "Developer ID Application: Demo (TEAM9)"},
        },
        project_dir=tmp_path,
    )
    with patch("unifypy.platforms.macos.dmg_packager.MacOSCodeSigner") as signer_cls:
        signer_inst = signer_cls.return_value
        signer_inst.check_codesign_available.return_value = True
        signer_inst.sign_artifact.return_value = False
        assert packager.package("dmg", app_dir, out_dmg) is False
        progress.on_error.assert_called()


def test_prepare_entitlements_does_not_clobber_macos_pyinstaller_overrides(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    (tmp_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    cfg_path = tmp_path / "build.json"
    cfg_path.write_text(
        json.dumps(
            {
                "name": "Demo",
                "entry": "main.py",
                "pyinstaller": {
                    "windowed": False,
                    "hidden_import": ["global_mod"],
                    "codesign_identity": "Developer ID Application: Old (OLD)",
                },
                "platforms": {
                    "macos": {
                        "microphone_usage_description": "Need microphone access for audio",
                        "pyinstaller": {
                            "windowed": True,
                            "hidden_import": ["mac_mod"],
                        },
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    with patch("unifypy.core.config.normalize_platform", return_value="macos"):
        cfg_mgr = ConfigManager(str(cfg_path), {"project_dir": str(tmp_path)})

    assert cfg_mgr.merged_config["pyinstaller"]["windowed"] is True
    assert cfg_mgr.merged_config["pyinstaller"]["hidden_import"] == ["mac_mod"]

    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=tmp_path)
    processor = MacOSPostProcessor(MagicMock(), MagicMock(), builder)
    processor.is_macos = lambda: True

    updated = processor.prepare_entitlements_config(
        cfg_mgr, tmp_path, SimpleNamespace(development=False, debug=False)
    )
    entitlements_path = updated.get("pyinstaller", {}).get("osx_entitlements_file")
    assert entitlements_path == str(tmp_path / "build" / "entitlements.plist")
    cfg_mgr.merged_config.setdefault("pyinstaller", {})[
        "osx_entitlements_file"
    ] = entitlements_path

    # macOS-specific pyinstaller overrides must stay intact!
    assert cfg_mgr.merged_config["pyinstaller"]["windowed"] is True
    assert cfg_mgr.merged_config["pyinstaller"]["hidden_import"] == ["mac_mod"]


def test_spec_identity_override_and_cache_hash_invalidation(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    plist_file = tmp_path / "custom.plist"
    plist_file.write_bytes(plistlib.dumps({"com.apple.security.network.client": True}))

    cfg_path = tmp_path / "build.json"
    cfg_path.write_text(
        json.dumps(
            {
                "name": "Demo",
                "entry": "main.py",
                "pyinstaller": {
                    "codesign_identity": "Developer ID Application: Old (OLD)",
                    "osx_entitlements_file": "custom.plist",
                },
                "platforms": {"macos": {}},
            }
        ),
        encoding="utf-8",
    )

    with patch("unifypy.core.config.normalize_platform", return_value="macos"):
        cfg_mgr = ConfigManager(str(cfg_path), {"project_dir": str(tmp_path)})

    cache = CacheManager(str(tmp_path))

    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    h1 = cache.calculate_config_hash(cfg_mgr.merged_config, "macos")

    # Changing UNIFYPY_CODESIGN_IDENTITY must invalidate cache hash and update spec.
    monkeypatch.setenv("UNIFYPY_CODESIGN_IDENTITY", "Developer ID Application: New (NEW)")
    h2 = cache.calculate_config_hash(cfg_mgr.merged_config, "macos")
    assert h2 != h1

    ctx = SimpleNamespace(
        config=cfg_mgr,
        project_dir=tmp_path,
        cache_manager=cache,
        args=SimpleNamespace(clean=False),
        progress=None,
    )
    plugin = PyInstallerPlugin(ctx)
    builder = PyInstallerConfigBuilder(current_platform="macos", project_dir=tmp_path)
    spec_file = plugin._ensure_spec_file(ctx, builder)
    assert "codesign_identity='Developer ID Application: New (NEW)'" in spec_file.read_text(
        encoding="utf-8"
    )

    # Explicitly forcing ad-hoc "-" must strip codesign_identity from .spec!
    monkeypatch.setenv("UNIFYPY_CODESIGN_IDENTITY", "-")
    h3 = cache.calculate_config_hash(cfg_mgr.merged_config, "macos")
    assert h3 != h2
    spec_file = plugin._ensure_spec_file(ctx, builder)
    assert "codesign_identity=" not in spec_file.read_text(encoding="utf-8")

    # Modifying entitlements file contents must also invalidate cache hash.
    plist_file.write_bytes(plistlib.dumps({"com.apple.security.network.client": False}))
    h4 = cache.calculate_config_hash(cfg_mgr.merged_config, "macos")
    assert h4 != h3
