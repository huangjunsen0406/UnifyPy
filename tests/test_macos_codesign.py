#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for macOS Developer ID & ad-hoc code signing and DMG artifact signing."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from unifypy.platforms.macos.dmg_packager import DMGPackager
from unifypy.platforms.macos.post_processor import MacOSPostProcessor
from unifypy.utils.macos_codesign import MacOSCodeSigner, resolve_codesign_identity


def test_resolve_codesign_identity_precedence(monkeypatch):
    cfg = {
        "pyinstaller": {"codesign_identity": "Developer ID Application: Top (TOP)"},
        "macos": {
            "codesign_identity": "Developer ID Application: Mac (MAC)",
            "pyinstaller": {"codesign_identity": "Developer ID Application: MacPy (MPY)"},
        },
    }
    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    assert resolve_codesign_identity(cfg) == "Developer ID Application: Mac (MAC)"

    monkeypatch.setenv("UNIFYPY_CODESIGN_IDENTITY", "Developer ID Application: Env (ENV)")
    assert resolve_codesign_identity(cfg) == "Developer ID Application: Env (ENV)"

    # Explicit "-" means ad-hoc, never treated as a Developer ID and overrides lower-precedence certs
    monkeypatch.setenv("UNIFYPY_CODESIGN_IDENTITY", "-")
    assert resolve_codesign_identity(cfg) is None
    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    assert (
        resolve_codesign_identity(
            {
                "pyinstaller": {"codesign_identity": "Developer ID Application: Top (TOP)"},
                "macos": {"codesign_identity": "-"},
            }
        )
        is None
    )


def test_sign_app_uses_adhoc_by_default_and_timestamp_for_developer_id(tmp_path):
    app_dir = tmp_path / "MyApp.app"
    (app_dir / "Contents" / "MacOS").mkdir(parents=True)
    entitlements = tmp_path / "entitlements.plist"
    entitlements.write_text("<plist/>", encoding="utf-8")

    signer = MacOSCodeSigner(verbose=False)
    signer.codesign_path = "/usr/bin/codesign"

    ok_res = SimpleNamespace(returncode=0, stderr="", stdout="")
    with patch("subprocess.run", return_value=ok_res) as run_mock:
        assert signer.sign_app_with_entitlements(app_dir, entitlements) is True
        # No pre-stripping call; only one codesign invocation
        assert run_mock.call_count == 1
        cmd = run_mock.call_args_list[-1][0][0]
        assert "--sign" in cmd and cmd[cmd.index("--sign") + 1] == "-"
        assert "--options" not in cmd
        assert "runtime" not in cmd
        assert "--timestamp" not in cmd
        assert "--entitlements" in cmd

    with patch("subprocess.run", return_value=ok_res) as run_mock:
        dev_id = "Developer ID Application: Demo Corp (TEAM123)"
        assert (
            signer.sign_app_with_entitlements(app_dir, entitlements, identity=dev_id)
            is True
        )
        assert run_mock.call_count == 1
        cmd = run_mock.call_args_list[-1][0][0]
        assert cmd[cmd.index("--sign") + 1] == dev_id
        assert "--timestamp" in cmd
        assert "--options" in cmd and "runtime" in cmd

    with patch("subprocess.run", return_value=ok_res) as run_mock:
        assert signer.verify_app_signature(app_dir) is True
        cmd = run_mock.call_args[0][0]
        assert cmd == ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app_dir)]


def test_post_processor_passes_resolved_identity_to_codesigner(tmp_path, monkeypatch):
    monkeypatch.setenv("UNIFYPY_CODESIGN_IDENTITY", "Developer ID Application: CI (CI123)")
    app_dir = tmp_path / "dist" / "MyApp.app"
    (app_dir / "Contents" / "Resources").mkdir(parents=True)

    signer = MagicMock()
    signer.check_codesign_available.return_value = True
    signer.sign_app_with_entitlements.return_value = True
    processor = MacOSPostProcessor(
        info_plist_updater=MagicMock(),
        macos_codesigner=signer,
        pyinstaller_builder=MagicMock(),
    )
    cfg = SimpleNamespace(get=lambda key, default=None: None)

    with patch.object(processor, "is_macos", return_value=True), patch.object(
        processor, "_update_info_plist", return_value=True
    ):
        assert processor.process_built_app("MyApp", tmp_path / "dist", cfg, tmp_path) is True

    signer.sign_app_with_entitlements.assert_called_once()
    assert (
        signer.sign_app_with_entitlements.call_args.kwargs.get("identity")
        == "Developer ID Application: CI (CI123)"
    )


def test_dmg_packager_signs_dmg_only_when_developer_id_present(tmp_path, monkeypatch):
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

    monkeypatch.delenv("UNIFYPY_CODESIGN_IDENTITY", raising=False)
    packager_adhoc = DMGPackager(
        None, runner, tool_mgr, {"name": "MyApp", "macos": {}}, project_dir=tmp_path
    )
    with patch("unifypy.platforms.macos.dmg_packager.MacOSCodeSigner") as signer_cls:
        assert packager_adhoc.package("dmg", app_dir, out_dmg) is True
        signer_cls.assert_not_called()

    dev_id = "Developer ID Application: Demo (TEAM9)"
    packager_signed = DMGPackager(
        None,
        runner,
        tool_mgr,
        {"name": "MyApp", "macos": {"codesign_identity": dev_id}},
        project_dir=tmp_path,
    )
    with patch("unifypy.platforms.macos.dmg_packager.MacOSCodeSigner") as signer_cls:
        signer_inst = signer_cls.return_value
        signer_inst.check_codesign_available.return_value = True
        signer_inst.sign_artifact.return_value = True
        assert packager_signed.package("dmg", app_dir, out_dmg) is True
        signer_inst.sign_artifact.assert_called_once_with(out_dmg, dev_id)
