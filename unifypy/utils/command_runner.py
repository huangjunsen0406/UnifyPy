#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Subprocess execution wrapper with live line streaming and structured failure details."""

import locale
import shutil
import subprocess
import sys
import threading
from typing import Callable, Dict, List, Optional, Tuple, Union

from .progress import ProgressManager


def get_subprocess_encoding() -> str:
    """Return preferred system output encoding (e.g. UTF-8 on Unix, OEM/ANSI on Windows)."""
    try:
        encoding = locale.getpreferredencoding(False)
        if encoding and encoding.lower() not in ("ascii", "ansi_x3.4-1968"):
            return encoding
    except Exception:
        pass
    return "utf-8"


def _drain_pipe(
    pipe,
    sink: List[str],
    line_callback: Optional[Callable[[str], None]],
) -> None:
    """Read *pipe* line-by-line until EOF without blocking the sibling stream."""
    try:
        for line in iter(pipe.readline, ""):
            sink.append(line)
            if line_callback is not None:
                line_callback(line)
    finally:
        pipe.close()


class SilentRunner:
    """Execute external commands with ``shell=False`` by default and stream output to ProgressManager."""

    def __init__(self, progress_manager: Optional[ProgressManager]):
        self.progress = progress_manager
        self.last_stdout: Optional[str] = None
        self.last_stderr: Optional[str] = None
        self.last_returncode: Optional[int] = None

    def run_command(
        self,
        command: Union[str, List[str]],
        stage: str,
        step_description: str = "",
        step_weight: int = 10,
        capture_output: bool = True,
        shell: bool = False,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
    ) -> bool:
        if self.progress and step_description:
            self.progress.update_stage(stage, advance=0, description=step_description)

        if self.progress:
            self.progress.command(command)

        try:
            returncode, stdout_text, stderr_text = self._execute_process(
                command,
                capture_output=capture_output,
                shell=shell,
                cwd=cwd,
                env=env,
            )
        except FileNotFoundError as exc:
            if self.progress:
                self.progress.on_error(
                    RuntimeError(f"命令未找到: {exc}"),
                    stage,
                    f"请确认相关工具已安装并位于 PATH 中。\n命令: {command}",
                )
            return False
        except KeyboardInterrupt:
            raise
        except OSError as exc:
            if self.progress:
                self.progress.on_error(exc, stage)
            return False

        self.last_returncode = returncode
        self.last_stdout = stdout_text
        self.last_stderr = stderr_text

        if returncode == 0:
            if self.progress:
                self.progress.update_stage(stage, advance=step_weight)
            return True

        cmd_str = " ".join(command) if isinstance(command, list) else str(command)
        detail_blocks: List[str] = []
        if stderr_text and stderr_text.strip():
            detail_blocks.append(f"[red]标准错误:[/red]\n{stderr_text.strip()}")
        if stdout_text and stdout_text.strip():
            detail_blocks.append(f"[yellow]标准输出:[/yellow]\n{stdout_text.strip()}")
        detail_blocks.append(f"[cyan]执行命令:[/cyan]\n{cmd_str}")

        if self.progress:
            self.progress.on_error(
                RuntimeError(f"命令执行失败 (返回码: {returncode})"),
                stage,
                "\n\n".join(detail_blocks),
            )
        return False

    def _execute_process(
        self,
        command: Union[str, List[str]],
        *,
        capture_output: bool,
        shell: bool,
        cwd: Optional[str],
        env: Optional[Dict[str, str]],
    ) -> Tuple[int, str, str]:
        encoding = get_subprocess_encoding()
        if not capture_output:
            completed = subprocess.run(
                command,
                shell=shell,
                text=True,
                encoding=encoding,
                errors="replace",
                cwd=cwd,
                env=env,
            )
            return completed.returncode, completed.stdout or "", completed.stderr or ""

        line_cb = (
            self.progress.feed_subprocess_line
            if (self.progress and hasattr(self.progress, "feed_subprocess_line"))
            else None
        )

        proc = subprocess.Popen(
            command,
            shell=shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding=encoding,
            errors="replace",
            bufsize=1,
            cwd=cwd,
            env=env,
        )

        stdout_lines: List[str] = []
        stderr_lines: List[str] = []
        out_thread = threading.Thread(
            target=_drain_pipe,
            args=(proc.stdout, stdout_lines, line_cb),
            daemon=True,
        )
        err_thread = threading.Thread(
            target=_drain_pipe,
            args=(proc.stderr, stderr_lines, line_cb),
            daemon=True,
        )
        out_thread.start()
        err_thread.start()

        try:
            returncode = proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            raise
        finally:
            out_thread.join(timeout=2)
            err_thread.join(timeout=2)

        return returncode, "".join(stdout_lines), "".join(stderr_lines)

    def run_python_script(
        self,
        script_path: str,
        args: List[str],
        stage: str,
        step_description: str = "",
        step_weight: int = 10,
    ) -> bool:
        command = [sys.executable, script_path, *args]
        return self.run_command(
            command, stage, step_description, step_weight, shell=False
        )

    def check_tool_available(self, tool_name: str) -> bool:
        """Return True if *tool_name* is on PATH or responds to --version/--help."""
        if shutil.which(tool_name) is not None:
            return True
        encoding = get_subprocess_encoding()
        for flag in ("--version", "--help"):
            try:
                result = subprocess.run(
                    [tool_name, flag],
                    capture_output=True,
                    text=True,
                    encoding=encoding,
                    errors="replace",
                )
                if result.returncode == 0:
                    return True
            except OSError:
                return False
        return False

    def get_tool_version(self, tool_name: str) -> Optional[str]:
        try:
            result = subprocess.run(
                [tool_name, "--version"],
                capture_output=True,
                text=True,
                encoding=get_subprocess_encoding(),
                errors="replace",
            )
            if result.returncode == 0 and result.stdout:
                return result.stdout.strip()
        except OSError:
            pass
        return None
