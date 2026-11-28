#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for ProgressManager output modes (TTY Live, GitHub Actions, Verbose, Quiet) and streaming SilentRunner."""

import sys
from io import StringIO

from rich.console import Console

from unifypy.core import logutil
from unifypy.utils.command_runner import SilentRunner
from unifypy.utils.progress import (
    MAX_LIVE_TAIL_LINES,
    OutputMode,
    ProgressManager,
    _LiveStageRenderable,
    clean_message,
)


def _make_buffered_progress(
    *,
    verbose: bool = False,
    quiet: bool = False,
    is_tty: bool = False,
    github_actions: bool = False,
):
    stream = StringIO()
    console = Console(
        file=stream,
        force_terminal=is_tty,
        soft_wrap=not is_tty,
        highlight=False,
        width=120,
    )
    pm = ProgressManager(
        verbose=verbose,
        quiet=quiet,
        console=console,
        is_tty=is_tty,
        github_actions=github_actions,
    )
    return pm, stream


def test_clean_message_strips_stacked_emojis():
    assert clean_message("ℹ️  ✅ ✅ spec 文件已生成: a.spec") == "spec 文件已生成: a.spec"
    assert clean_message("  • 🔨 查找模板...") == "查找模板..."
    assert clean_message("普通文本") == "普通文本"


def test_tty_live_rolling_tail_caps_at_5_lines_and_collapses():
    pm, stream = _make_buffered_progress(is_tty=True)
    assert pm.mode == OutputMode.TTY_LIVE

    pm.start()
    pm.start_stage("可执行文件构建", "PyInstaller 打包")
    for idx in range(1, 9):
        pm.feed_subprocess_line(f"{idx * 100} INFO: Analyzing module_{idx}.py")

    # Rolling tail retains only the latest MAX_LIVE_TAIL_LINES (5) lines
    assert len(pm._tail_lines) == MAX_LIVE_TAIL_LINES
    assert pm._tail_lines[0] == "400 INFO: Analyzing module_4.py"
    assert pm._tail_lines[-1] == "800 INFO: Analyzing module_8.py"

    # Render snapshot of live view to verify `│` prefix formatting
    render_buf = StringIO()
    snap_console = Console(file=render_buf, force_terminal=False, width=100)
    snap_console.print(_LiveStageRenderable(pm, "可执行文件构建"))
    snap_text = render_buf.getvalue()
    assert "可执行文件构建" in snap_text
    assert "│ 800 INFO: Analyzing module_8.py" in snap_text
    assert "module_1.py" not in snap_text

    pm.complete_stage("可执行文件构建")
    pm.stop()

    assert "可执行文件构建完成" in stream.getvalue()


def test_github_actions_mode_emits_collapsible_groups_and_annotations(tmp_path):
    pm, stream = _make_buffered_progress(github_actions=True)
    assert pm.mode == OutputMode.GITHUB_ACTIONS

    pm.start()
    pm.start_stage("可执行文件构建")
    pm.command(["pyinstaller", "-y", "app.spec"])
    pm.feed_subprocess_line("1420 INFO: Analyzing main.py")
    pm.complete_stage("可执行文件构建")

    pm.start_stage("安装包生成")
    pm.on_error(RuntimeError("ISCC 编译失败"), "安装包生成")
    pm.stop()

    out = stream.getvalue()
    group_pos = out.index("::group::可执行文件构建")
    line_pos = out.index("1420 INFO: Analyzing main.py")
    end_pos = out.index("::endgroup::")
    done_pos = out.index("✓ 可执行文件构建完成")
    assert group_pos < line_pos < end_pos < done_pos
    assert "::error title=安装包生成::ISCC 编译失败" in out


def test_ci_long_paths_do_not_wrap_at_80_columns(tmp_path):
    pm, stream = _make_buffered_progress(verbose=True, is_tty=False)
    pm.start()
    pm.start_stage("安装包生成")

    long_win_path = (
        r"D:\a\py-xiaozhi\py-xiaozhi\.venv\lib\site-packages\unifypy\templates"
        r"\very_long_directory_name\setup_installer_script.iss"
    )
    pm.info(f"✅ ✅ 配置文件路径: {long_win_path}")
    pm.command([r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", "/Q", long_win_path])
    pm.complete_stage("安装包生成")

    artifact_a = tmp_path / "app.deb"
    artifact_b = tmp_path / "app.rpm"
    artifact_a.write_bytes(b"1234")
    artifact_b.write_bytes(b"56789")
    pm.show_success({"安装包": [str(artifact_a), str(artifact_b)]})
    pm.stop()

    output = stream.getvalue()
    assert long_win_path in output
    assert "✅" not in output
    assert "ℹ️" not in output
    assert str(artifact_a) in output
    assert str(artifact_b) in output


def test_silent_runner_streams_lines_and_preserves_stdout_stderr():
    pm, _ = _make_buffered_progress(is_tty=True)
    runner = SilentRunner(pm)

    pm.start()
    pm.start_stage("测试阶段")
    ok = runner.run_command(
        [
            sys.executable,
            "-c",
            "import sys; print('out-1'); print('out-2'); print('err-1', file=sys.stderr)",
        ],
        stage="测试阶段",
        step_description="运行流式子进程",
    )
    assert ok is True
    assert "out-1" in (runner.last_stdout or "")
    assert "out-2" in (runner.last_stdout or "")
    assert "err-1" in (runner.last_stderr or "")
    assert any("out-2" in line for line in pm._tail_lines)
    assert any("err-1" in line for line in pm._tail_lines)
    pm.complete_stage("测试阶段")
    pm.stop()


def test_quiet_mode_suppresses_stages_but_keeps_warnings_and_artifacts(tmp_path):
    pm, stream = _make_buffered_progress(quiet=True)
    pm.start()
    pm.start_stage("环境检查")
    pm.info("这条不应显示")
    pm.warning("⚠️ 磁盘空间提示")
    pm.complete_stage("环境检查")

    artifact = tmp_path / "out.dmg"
    artifact.write_bytes(b"abc")
    pm.show_success({"安装包": str(artifact)})

    output = stream.getvalue()
    assert "环境检查" not in output
    assert "这条不应显示" not in output
    assert "磁盘空间提示" in output
    assert f"安装包: {artifact}" in output


def test_logutil_bridge_and_silent_schema_missing(capsys):
    pm, stream = _make_buffered_progress(verbose=True)
    handler = logutil.ProgressLogHandler(pm)
    logutil.logger.addHandler(handler)
    try:
        logutil._schema_missing_logged = False
        logutil.warn_once_schema_missing()
        logutil.warn("示例配置警告")
    finally:
        logutil.logger.removeHandler(handler)

    captured_stdout = capsys.readouterr().out
    rendered = stream.getvalue()
    assert "jsonschema" not in captured_stdout
    assert "jsonschema" not in rendered
    assert "示例配置警告" in rendered
