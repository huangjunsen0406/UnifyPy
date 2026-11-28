#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for shared Linux payload staging, launcher scripts, and .desktop generation."""

from unifypy.platforms.linux.common import (
    copy_application_payload,
    detect_main_executable,
    render_desktop_entry,
    render_launcher_script,
)


def test_detect_and_copy_onedir_payload(tmp_path):
    src = tmp_path / "dist_app"
    src.mkdir()
    main_bin = src / "MyApp"
    main_bin.write_text("binary", encoding="utf-8")
    internal = src / "_internal"
    internal.mkdir()
    (internal / "lib.so").write_text("so", encoding="utf-8")

    assert detect_main_executable(src, "myapp") == "MyApp"

    dest = tmp_path / "staged"
    exe_name = copy_application_payload(src, dest, executable_name="MyApp")
    assert exe_name == "MyApp"
    assert (dest / "MyApp").is_file()
    assert (dest / "_internal" / "lib.so").is_file()


def test_render_launcher_and_desktop_entry():
    launcher = render_launcher_script("/opt/demo", "demo-bin")
    assert 'APP_DIR="/opt/demo"' in launcher
    assert "_internal:${LD_LIBRARY_PATH}" in launcher
    assert 'exec "$APP_DIR/demo-bin" "$@"' in launcher

    desktop = render_desktop_entry(
        display_name="演示应用",
        exec_command="/usr/local/bin/demo",
        working_dir="/opt/demo",
        icon_name="demo",
        comment="测试说明",
        categories="Development;",
        terminal=False,
        version="2.0.0",
        keywords=["python", "tool"],
    )
    assert "Name=演示应用" in desktop
    assert "Exec=/usr/local/bin/demo" in desktop
    assert "Path=/opt/demo" in desktop
    assert "Terminal=false" in desktop
    assert "Keywords=python;tool;" in desktop
