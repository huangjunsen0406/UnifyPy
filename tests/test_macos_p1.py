#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""P1 regression tests: safe .app rename, exit code on packaging failure, exact notarize target,
notary password redaction, notary status check, and DMG --hide-extension."""

import json
import subprocess
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from unifypy.core.context import BuildContext
from unifypy.core.engine import Engine
from unifypy.core.events import ON_SUCCESS
from unifypy.platforms.macos.dmg_packager import DMGPackager
from unifypy.platforms.macos.post_processor import MacOSPostProcessor
from unifypy.plugins.packaging_plugin import PackagingPlugin
from unifypy.plugins.summary_plugin import SummaryPlugin
from unifypy.utils.macos_notarize import notarize_and_staple


def test_rename_app_bundle_case_only_preserves_contents(tmp_path):
    dist_dir = tmp_path / "dist"
    app_path = dist_dir / "myapp.app"
    marker = app_path / "Contents" / "MacOS" / "myapp"
    marker.parent.mkdir(parents=True)
    marker.write_text("binary", encoding="utf-8")

    processor = MacOSPostProcessor(MagicMock(), MagicMock(), MagicMock())
    renamed = processor._rename_app_bundle(app_path, dist_dir, "MyApp")

    assert renamed == dist_dir / "MyApp.app"
    assert (renamed / "Contents" / "MacOS" / "myapp").read_text(encoding="utf-8") == "binary"
    # Verify actual directory entry name on disk matches target casing
    assert "MyApp.app" in {p.name for p in dist_dir.iterdir()}


def test_rename_app_bundle_rejects_path_traversal_without_deleting_outside(tmp_path):
    dist_dir = tmp_path / "dist"
    app_path = dist_dir / "myapp.app"
    (app_path / "Contents").mkdir(parents=True)

    outside_victim = tmp_path / "Outside.app"
    outside_victim.mkdir()
    (outside_victim / "keep.txt").write_text("important", encoding="utf-8")

    processor = MacOSPostProcessor(MagicMock(), MagicMock(), MagicMock())
    for bad_name in ("../Outside", "sub/App", "/tmp/Evil", "..", ".", "bad\\name"):
        with pytest.raises(ValueError, match="display_name"):
            processor._rename_app_bundle(app_path, dist_dir, bad_name)

    assert (outside_victim / "keep.txt").read_text(encoding="utf-8") == "important"
    assert app_path.exists()


def test_dmg_hide_extension_includes_filename_argument(tmp_path):
    app_dir = tmp_path / "MyApp.app"
    app_dir.mkdir()
    out_dmg = tmp_path / "installer" / "MyApp.dmg"

    packager = DMGPackager(None, MagicMock(), MagicMock(), {"name": "MyApp"})

    cmd_bool = packager._build_create_dmg_command(
        {"hide_extension": True, "verbose": True}, app_dir, out_dmg, "create-dmg"
    )
    idx = cmd_bool.index("--hide-extension")
    assert cmd_bool[idx + 1] == "MyApp.app"
    assert "--hdiutil-verbose" in cmd_bool

    cmd_str = packager._build_create_dmg_command(
        {"hide_extension": "Custom.app"}, app_dir, out_dmg, "create-dmg"
    )
    idx = cmd_str.index("--hide-extension")
    assert cmd_str[idx + 1] == "Custom.app"

    cmd_list = packager._build_create_dmg_command(
        {"hide_extension": ["MyApp.app", "README.txt"]}, app_dir, out_dmg, "create-dmg"
    )
    pairs = [
        cmd_list[i + 1]
        for i, token in enumerate(cmd_list)
        if token == "--hide-extension"
    ]
    assert pairs == ["MyApp.app", "README.txt"]


def test_packaging_all_formats_failed_raises_and_sets_nonzero_exit_code(tmp_path):
    class FailingPackager:
        def __init__(self, *args, **kwargs):
            pass

        def validate_config(self, fmt):
            return []

        def get_output_filename(self, fmt, name, version):
            return f"{name}-{version}.{fmt}"

        def package(self, fmt, src, dst):
            return False

    args = SimpleNamespace(
        project_dir=str(tmp_path),
        skip_installer=False,
        parallel=False,
        notarize=True,
        format="dmg",
    )
    ctx = BuildContext(args)
    ctx.dist_dir = tmp_path / "dist"
    (ctx.dist_dir / "Demo.app").mkdir(parents=True)
    ctx.installer_dir = tmp_path / "installer"
    ctx.installer_dir.mkdir()
    ctx.progress = MagicMock()
    ctx.config = SimpleNamespace(
        current_platform="macos",
        merged_config={"name": "Demo", "version": "1.0.0"},
        get=lambda k, d=None: {"name": "Demo", "version": "1.0.0"}.get(k, d),
        get_platform_config=lambda p: {"formats": ["dmg"]},
        get_pyinstaller_config=lambda: {"onefile": False},
        preprocess_paths=lambda cfg: cfg,
    )
    ctx.packager_registry = SimpleNamespace(
        is_format_supported=lambda p, f: f == "dmg",
        get_packager=lambda p, f: FailingPackager if f == "dmg" else None,
    )

    on_success_called = []
    engine = Engine(ctx, MagicMock())
    PackagingPlugin(ctx).register(engine.bus)
    engine.bus.subscribe(ON_SUCCESS, lambda _c: on_success_called.append(True))

    with patch.object(PackagingPlugin, "_maybe_notarize") as notarize_mock:
        exit_code = engine.run()

    assert exit_code == 1
    assert ctx.errors
    assert not on_success_called
    notarize_mock.assert_not_called()


def test_notarize_and_summary_use_exact_built_dmg_not_lexicographically_last(tmp_path):
    class FakeDMGPackager:
        def __init__(self, *args, **kwargs):
            pass

        def validate_config(self, fmt):
            return []

        def get_output_filename(self, fmt, name, version):
            return f"{name}-{version}.dmg"

        def package(self, fmt, src, dst):
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(b"new-dmg")
            return True

    args = SimpleNamespace(
        project_dir=str(tmp_path),
        skip_exe=True,
        skip_installer=False,
        parallel=False,
        notarize=True,
        format="dmg",
    )
    ctx = BuildContext(args)
    ctx.dist_dir = tmp_path / "dist"
    (ctx.dist_dir / "Demo.app").mkdir(parents=True)
    ctx.installer_dir = tmp_path / "installer"
    ctx.installer_dir.mkdir()
    # Pre-existing stale DMG that sorts AFTER Demo-2.0.dmg alphabetically!
    stale_dmg = ctx.installer_dir / "Z-Old.dmg"
    stale_dmg.write_bytes(b"old-dmg")

    ctx.progress = MagicMock()
    ctx.config = SimpleNamespace(
        current_platform="macos",
        merged_config={"name": "Demo", "version": "2.0"},
        get=lambda k, d=None: {"name": "Demo", "version": "2.0"}.get(k, d),
        get_platform_config=lambda p: {"formats": ["dmg"]},
        get_pyinstaller_config=lambda: {"onefile": False},
        preprocess_paths=lambda cfg: cfg,
    )
    ctx.packager_registry = SimpleNamespace(
        is_format_supported=lambda p, f: f == "dmg",
        get_packager=lambda p, f: FakeDMGPackager if f == "dmg" else None,
    )

    plugin = PackagingPlugin(ctx)
    captured_targets = []

    def fake_notarize(c, platform, source_artifact):
        captured_targets.append(plugin._locate_notarize_target(c, source_artifact))

    with patch.object(plugin, "_maybe_notarize", side_effect=fake_notarize):
        plugin.generate_installers(ctx)

    expected_dmg = ctx.installer_dir / "Demo-2.0.dmg"
    assert captured_targets == [expected_dmg]

    # SummaryPlugin must also report only the newly generated installer, not Z-Old.dmg.
    SummaryPlugin(ctx).on_success(ctx)
    shown = ctx.progress.show_success.call_args[0][0]
    assert shown["安装包"] == str(expected_dmg)


def test_notarize_timeout_and_failure_redact_password(tmp_path):
    target = tmp_path / "Demo.dmg"
    target.write_bytes(b"dmg")
    secret = "abcd-efgh-ijkl-mnop"

    timeout_err = subprocess.TimeoutExpired(
        cmd=["xcrun", "notarytool", "submit", str(target), "--password", secret],
        timeout=3600,
    )
    with patch("unifypy.utils.macos_notarize.can_notarize", return_value=True), patch(
        "unifypy.utils.macos_notarize.subprocess.run", side_effect=timeout_err
    ):
        with pytest.raises(RuntimeError) as exc_info:
            notarize_and_staple(
                target,
                apple_id="dev@example.com",
                team_id="TEAM123",
                password=secret,
            )
    assert secret not in str(exc_info.value)
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__suppress_context__ is True

    fail_res = MagicMock(returncode=1, stdout="", stderr=f"auth error for {secret}")
    with patch("unifypy.utils.macos_notarize.can_notarize", return_value=True), patch(
        "unifypy.utils.macos_notarize.subprocess.run", return_value=fail_res
    ):
        with pytest.raises(RuntimeError) as exc_info2:
            notarize_and_staple(
                target,
                apple_id="dev@example.com",
                team_id="TEAM123",
                password=secret,
            )
    assert secret not in str(exc_info2.value)
    assert "***" in str(exc_info2.value)


def test_notarize_checks_accepted_status_before_stapling(tmp_path):
    target = tmp_path / "Demo.dmg"
    target.write_bytes(b"dmg")

    # Exit code 0 with status="Invalid" MUST fail and NOT run stapler.
    invalid_json = json.dumps(
        {"status": "Invalid", "id": "sub-1234", "message": "Processing complete"}
    )
    with patch("unifypy.utils.macos_notarize.can_notarize", return_value=True), patch(
        "unifypy.utils.macos_notarize.subprocess.run",
        return_value=MagicMock(returncode=0, stdout=invalid_json, stderr=""),
    ) as run_mock:
        with pytest.raises(RuntimeError, match="status=Invalid.*sub-1234"):
            notarize_and_staple(target, profile="myprofile")
        assert run_mock.call_count == 1
        submit_argv = run_mock.call_args[0][0]
        assert "--output-format" in submit_argv and "json" in submit_argv

    # Exit code 0 with status="Accepted" succeeds and staples.
    accepted_json = json.dumps({"status": "Accepted", "id": "sub-5678"})
    with patch("unifypy.utils.macos_notarize.can_notarize", return_value=True), patch(
        "unifypy.utils.macos_notarize.subprocess.run",
        side_effect=[
            MagicMock(returncode=0, stdout=accepted_json, stderr=""),
            MagicMock(returncode=0, stdout="The staple and validate action worked!", stderr=""),
        ],
    ) as run_mock:
        assert notarize_and_staple(target, profile="myprofile") is True
        assert run_mock.call_count == 2
