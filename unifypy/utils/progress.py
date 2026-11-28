#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Unified terminal and CI build output manager with TTY rolling tail and GitHub Actions groups."""

import os
import re
import shlex
import sys
import threading
import time
from collections import deque
from enum import Enum
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, List, Optional, Set, Tuple, Union

from rich import box
from rich.console import Console, ConsoleOptions, RenderResult
from rich.live import Live
from rich.panel import Panel
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from unifypy.utils.paths import calculate_path_size, format_bytes, format_duration

# Strip legacy leading emojis/bullets so callers never cause double prefixes.
_LEADING_DECORATION_RE = re.compile(
    r"^[\s•·✅❌⚠ℹ🔍🔨🔧📋🚀🔄🔐📜🗑🎉✨⏱📁💡🔌🔎\ufe0f]+"
)
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

MAX_LIVE_TAIL_LINES = 5
MAX_ERROR_TAIL_LINES = 20


class OutputMode(Enum):
    QUIET = "quiet"
    VERBOSE = "verbose"
    TTY_LIVE = "tty_live"
    GITHUB_ACTIONS = "github_actions"
    PLAIN_STREAM = "plain_stream"


def clean_message(text: str) -> str:
    """Remove leading decorative emojis, bullets, and whitespace from *text*."""
    if not text:
        return ""
    cleaned = _LEADING_DECORATION_RE.sub("", str(text)).strip()
    return cleaned if cleaned else str(text).strip()


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE_RE.sub("", text)


def _format_command_for_display(command: Union[str, List[str]]) -> str:
    if isinstance(command, str):
        return command.strip()
    formatted_parts: List[str] = []
    for arg in command:
        text = str(arg)
        if not text:
            formatted_parts.append('""')
        elif any(ch.isspace() for ch in text) and not (
            text.startswith('"') and text.endswith('"')
        ):
            formatted_parts.append(f'"{text}"')
        else:
            formatted_parts.append(
                shlex.quote(text) if os.name != "nt" and " " in text else text
            )
    return " ".join(formatted_parts)


class _LiveStageRenderable:
    """Render active stage header + rolling 5-line subprocess tail in interactive TTYs."""

    def __init__(self, manager: "ProgressManager", stage_name: str):
        self._manager = manager
        self._stage_name = stage_name
        self._spinner = Spinner("dots", style="cyan")

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        start_ts = self._manager.stage_start_times.get(self._stage_name, time.time())
        elapsed_str = format_duration(time.time() - start_ts)

        with self._manager._lock:
            step_hint = self._manager._active_step_hint
            tail_snapshot = list(self._manager._tail_lines)

        header = Text(no_wrap=True, overflow="ellipsis")
        spinner_text = self._spinner.render(time.time())
        if isinstance(spinner_text, Text):
            header.append_text(spinner_text)
        else:
            header.append(str(spinner_text), style="cyan")
        header.append(f" {self._stage_name}", style="bold")
        if step_hint and step_hint != self._stage_name:
            header.append(f" · {step_hint}", style="dim")
        header.append(f"  {elapsed_str}", style="cyan")
        yield header

        for raw_line in tail_snapshot:
            yield Text(f"  │ {raw_line}", style="dim", no_wrap=True, overflow="ellipsis")


class ProgressManager:
    """Single source of user-facing build stages, rolling subprocess output, and summaries.

    Output modes:
    - ``TTY_LIVE``: interactive terminal default — inline spinner + 5-line rolling tail
      that collapses into a single ``✓ <stage> (time)`` line upon stage completion.
    - ``GITHUB_ACTIONS``: wraps each stage in native ``::group::`` / ``::endgroup::`` so
      logs stream live while running and auto-collapse into ``▸`` when finished.
    - ``VERBOSE``: full non-erasing stream of stages, commands, and subprocess lines.
    - ``PLAIN_STREAM``: non-TTY pipe / log file — concise static stage summary lines.
    - ``QUIET``: suppresses stages/progress; prints only warnings, errors, and artifacts.
    """

    def __init__(
        self,
        verbose: bool = False,
        quiet: bool = False,
        *,
        console: Optional[Console] = None,
        is_tty: Optional[bool] = None,
        github_actions: Optional[bool] = None,
    ):
        self.quiet: bool = bool(quiet)
        self.verbose: bool = bool(verbose) and not self.quiet

        in_github = (
            os.environ.get("GITHUB_ACTIONS", "").lower() == "true"
            if github_actions is None
            else bool(github_actions)
        )
        detected_tty = (
            (sys.stdout.isatty() and not bool(os.environ.get("CI")) and not in_github)
            if is_tty is None
            else bool(is_tty)
        )
        self.is_tty: bool = detected_tty

        if self.quiet:
            self.mode = OutputMode.QUIET
        elif self.verbose:
            self.mode = OutputMode.VERBOSE
        elif in_github:
            self.mode = OutputMode.GITHUB_ACTIONS
        elif self.is_tty:
            self.mode = OutputMode.TTY_LIVE
        else:
            self.mode = OutputMode.PLAIN_STREAM

        if console is not None:
            self.console = console
        elif self.mode == OutputMode.TTY_LIVE:
            self.console = Console(highlight=False)
        else:
            self.console = Console(soft_wrap=True, highlight=False)

        self.current_stage: str = ""
        self.started: bool = False
        self._build_start_time: float = time.time()
        self._last_step_message: str = ""
        self._active_step_hint: str = ""
        self._completed_stages: Set[str] = set()
        self._reported_errors: Set[Tuple[str, str]] = set()
        self._github_group_open: bool = False

        self._lock = threading.Lock()
        self._tail_lines: Deque[str] = deque(maxlen=MAX_LIVE_TAIL_LINES)
        self._error_tail_lines: Deque[str] = deque(maxlen=MAX_ERROR_TAIL_LINES)
        self._live: Optional[Live] = None

        self.stage_start_times: Dict[str, float] = {}
        self.stage_durations: Dict[str, float] = {}

    @property
    def _out_console(self) -> Console:
        if self._live is not None:
            return self._live.console
        return self.console

    def start(self) -> None:
        self._build_start_time = time.time()
        self.started = not self.quiet

    def stop(self) -> None:
        self._stop_live_stage()
        self._close_github_group()
        self.started = False

    def _stop_live_stage(self) -> None:
        if self._live is not None:
            try:
                self._live.stop()
            except Exception:
                pass
            self._live = None

    def _close_github_group(self) -> None:
        if self._github_group_open:
            self.console.print("::endgroup::")
            self._github_group_open = False

    def start_stage(
        self, stage_name: str, description: str = "", total: int = 100
    ) -> None:
        if self.current_stage == stage_name and stage_name not in self._completed_stages:
            return

        self._stop_live_stage()
        self._close_github_group()

        self.current_stage = stage_name
        self._completed_stages.discard(stage_name)
        self.stage_start_times[stage_name] = time.time()
        self._last_step_message = ""
        with self._lock:
            self._active_step_hint = clean_message(description) if description else ""
            self._tail_lines.clear()
            self._error_tail_lines.clear()

        if self.mode == OutputMode.QUIET:
            return
        if self.mode == OutputMode.GITHUB_ACTIONS:
            self.console.print(f"::group::{stage_name}")
            self._github_group_open = True
            return
        if self.mode == OutputMode.TTY_LIVE:
            self._live = Live(
                _LiveStageRenderable(self, stage_name),
                console=self.console,
                refresh_per_second=12,
                transient=True,
            )
            self._live.start()
            return

        self.console.print(f"\n[bold cyan]==>[/bold cyan] [bold]{stage_name}[/bold]")

    def update_stage(
        self,
        stage_name: str,
        advance: int = 1,
        description: Optional[str] = None,
        absolute: bool = False,
    ) -> None:
        if self.mode == OutputMode.QUIET or not description:
            return

        cleaned_desc = clean_message(description)
        if not cleaned_desc or cleaned_desc == self._last_step_message:
            return
        self._last_step_message = cleaned_desc

        if self.mode == OutputMode.TTY_LIVE:
            with self._lock:
                self._active_step_hint = cleaned_desc
            return

        if self.mode in (OutputMode.VERBOSE, OutputMode.GITHUB_ACTIONS):
            self.console.print(f"  [dim]•[/dim] {cleaned_desc}")

    def feed_subprocess_line(self, line: str) -> None:
        """Receive one live stdout/stderr line from a running external tool."""
        cleaned = _strip_ansi(line).strip()
        if not cleaned:
            return

        with self._lock:
            self._tail_lines.append(cleaned)
            self._error_tail_lines.append(cleaned)

        if self.mode == OutputMode.VERBOSE:
            self.console.print(f"    [dim]│ {cleaned}[/dim]")
        elif self.mode == OutputMode.GITHUB_ACTIONS:
            self.console.print(f"    {cleaned}")

    def complete_stage(self, stage_name: Optional[str] = None) -> None:
        target_stage = stage_name or self.current_stage
        if not target_stage or target_stage in self._completed_stages:
            return

        self._completed_stages.add(target_stage)
        self._last_step_message = ""
        self._stop_live_stage()
        self._close_github_group()

        start_time = self.stage_start_times.get(target_stage)
        duration_suffix = ""
        if start_time is not None:
            elapsed = time.time() - start_time
            self.stage_durations[target_stage] = elapsed
            duration_suffix = f" [dim]({format_duration(elapsed)})[/dim]"

        if self.mode == OutputMode.QUIET:
            return

        indent = "" if self.mode in (OutputMode.TTY_LIVE, OutputMode.GITHUB_ACTIONS) else "  "
        self.console.print(f"{indent}[green]✓[/green] {target_stage}完成{duration_suffix}")

    def command(self, cmd: Union[str, List[str]]) -> None:
        """Display an executed external command."""
        if self.mode == OutputMode.QUIET:
            return
        display_cmd = _format_command_for_display(cmd)
        if self.mode == OutputMode.TTY_LIVE:
            with self._lock:
                self._tail_lines.append(f"$ {display_cmd}")
            return
        if self.mode in (OutputMode.VERBOSE, OutputMode.GITHUB_ACTIONS):
            self.console.print(f"  [dim]$ {display_cmd}[/dim]")

    def info(self, message: str) -> None:
        if self.mode == OutputMode.QUIET:
            return
        cleaned = clean_message(message)
        if not cleaned or cleaned == self._last_step_message:
            return
        self._last_step_message = cleaned

        if self.mode == OutputMode.TTY_LIVE:
            with self._lock:
                self._tail_lines.append(cleaned)
            return
        if self.mode in (OutputMode.VERBOSE, OutputMode.GITHUB_ACTIONS):
            self.console.print(f"  [cyan]•[/cyan] {cleaned}")

    def success(self, message: str) -> None:
        if self.mode == OutputMode.QUIET:
            return
        cleaned = clean_message(message)
        if not cleaned:
            return
        self._out_console.print(f"  [green]✓[/green] {cleaned}")

    def warning(self, message: str) -> None:
        cleaned = clean_message(message)
        if not cleaned:
            return
        self._out_console.print(f"  [yellow]![/yellow] [yellow]{cleaned}[/yellow]")

    def on_error(self, error: Exception, stage: str = "", details: str = "") -> None:
        error_text = clean_message(str(error))
        stage_label = stage or self.current_stage or "构建"
        dedup_key = (stage_label, error_text)
        if dedup_key in self._reported_errors:
            return
        self._reported_errors.add(dedup_key)

        with self._lock:
            tail_context = list(self._error_tail_lines)

        self._stop_live_stage()
        self._close_github_group()

        if not details and tail_context:
            details = "[dim]最近子进程输出:[/dim]\n" + "\n".join(tail_context[-12:])

        suggestions = self.build_error_suggestions(error, stage_label, details=details)

        if self.mode == OutputMode.GITHUB_ACTIONS:
            self.console.print(f"::error title={stage_label}::{error_text}")

        if self.mode != OutputMode.TTY_LIVE:
            self.console.print(
                f"\n[bold red]✗ 构建失败 [{stage_label}][/bold red]: {error_text}"
            )
            if details:
                for line in details.strip().splitlines():
                    self.console.print(f"  {line}")
            if suggestions:
                self.console.print("  [yellow]排查建议:[/yellow]")
                for hint in suggestions:
                    self.console.print(f"    {hint}")
            return

        body_parts = [f"[red]✗ {stage_label}[/red]\n[bold]{error_text}[/bold]"]
        if details:
            body_parts.append(details.strip())
        if suggestions:
            body_parts.append("[yellow]排查建议:[/yellow]\n" + "\n".join(suggestions))

        self.console.print(
            Panel(
                "\n\n".join(body_parts),
                title="[red]构建失败[/red]",
                border_style="red",
            )
        )

    @staticmethod
    def build_error_suggestions(
        error: Exception, stage: str, details: str = ""
    ) -> List[str]:
        """Build actionable recovery hints for a failed build stage."""
        suggestions: List[str] = []
        error_lower = str(error).lower()
        details_lower = (details or "").lower()
        combined = f"{error_lower}\n{details_lower}"

        if "permission" in error_lower or "access" in error_lower:
            suggestions.append("• 检查输出目录或目标文件的读写权限")

        if "not found" in error_lower or "command not found" in error_lower:
            suggestions.append("• 确认所需打包工具已安装并位于 PATH 中")

        is_non_empty_dist = any(
            token in combined
            for token in (
                "is not empty",
                "not empty",
                "remove the output directory",
                "输出目录非空",
            )
        ) or ("非空" in error_lower)

        if is_non_empty_dist or "--clean" in error_lower:
            suggestions.append("• 使用 `unifypy <project_dir> --clean` 清理输出目录后重试")
            suggestions.append("• UnifyPy 默认传入 `pyinstaller -y`，请确认未直接调用外部裸命令")
        elif "pyinstaller" in error_lower or "pyinstaller" in stage.lower():
            suggestions.append("• 尝试升级 PyInstaller: pip install --upgrade pyinstaller")
            suggestions.append("• 使用 `--verbose` 查看缺失依赖或隐藏导入模块")

        if stage == "环境检查":
            suggestions.append("• 检查 build.json 配置字段与项目入口文件路径")

        return suggestions

    @staticmethod
    def _iter_artifact_entries(
        output_info: Dict[str, Any]
    ) -> Iterable[Tuple[str, str]]:
        for artifact_kind, value in output_info.items():
            if isinstance(value, (list, tuple)):
                for item in value:
                    if item:
                        yield artifact_kind, str(item)
            elif value:
                yield artifact_kind, str(value)

    def show_success(self, output_info: Dict[str, Any]) -> None:
        self._stop_live_stage()
        self._close_github_group()

        entries = list(self._iter_artifact_entries(output_info))
        if self.mode == OutputMode.QUIET:
            for artifact_kind, file_path in entries:
                self.console.print(f"{artifact_kind}: {file_path}")
            return

        total_elapsed = format_duration(time.time() - self._build_start_time)
        rows: List[Tuple[str, str, str]] = []
        for artifact_kind, file_path in entries:
            try:
                size_str = format_bytes(calculate_path_size(Path(file_path)))
            except OSError:
                size_str = "-"
            rows.append((artifact_kind, file_path, size_str))

        if self.mode != OutputMode.TTY_LIVE:
            self.console.print(
                f"\n[bold green]✓ 构建成功[/bold green] [dim](总用时 {total_elapsed})[/dim]"
            )
            kind_width = max((len(k) for k, _, _ in rows), default=4)
            for artifact_kind, file_path, size_str in rows:
                padding = " " * max(1, (kind_width - len(artifact_kind)) * 2 + 2)
                self.console.print(
                    f"  [cyan]{artifact_kind}[/cyan]{padding}{file_path}  [yellow]({size_str})[/yellow]"
                )
            return

        if not rows:
            self.console.print(
                f"\n[bold green]✓ 构建成功[/bold green] [dim](总用时 {total_elapsed})[/dim]"
            )
            return

        table = Table(
            title=f"✓ 构建成功 (总用时 {total_elapsed})",
            title_style="bold green",
            box=box.SIMPLE_HEAD,
            show_header=True,
            header_style="bold",
            pad_edge=False,
        )
        table.add_column("类型", style="cyan", no_wrap=True)
        table.add_column("产物路径", style="green", overflow="fold")
        table.add_column("大小", style="yellow", justify="right", no_wrap=True)

        for artifact_kind, file_path, size_str in rows:
            table.add_row(artifact_kind, file_path, size_str)

        self.console.print()
        self.console.print(table)
