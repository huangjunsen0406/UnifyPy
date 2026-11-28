#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Cross-platform raw keyboard input and ANSI terminal control primitives."""

import os
import sys
from typing import Optional

try:
    import select
    import termios
    import tty

    HAS_TERMIOS = True
except ImportError:
    HAS_TERMIOS = False

try:
    import msvcrt

    HAS_MSVCRT = True
except ImportError:
    HAS_MSVCRT = False

_ANSI_CODES = {
    "cyan": "\033[96m",
    "green": "\033[92m",
    "yellow": "\033[93m",
    "blue": "\033[94m",
    "gray": "\033[90m",
    "red": "\033[91m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "reset": "\033[0m",
}

_WIN_ARROW_MAP = {
    b"H": "up",
    b"P": "down",
    b"M": "right",
    b"K": "left",
}

_UNIX_ARROW_MAP = {
    "A": "up",
    "B": "down",
    "C": "right",
    "D": "left",
}

_windows_ansi_initialized = False


def is_interactive_tty() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def enable_windows_ansi() -> None:
    """Enable VT100 escape sequence processing on Windows consoles once."""
    global _windows_ansi_initialized
    if _windows_ansi_initialized or not sys.platform.startswith("win"):
        return
    _windows_ansi_initialized = True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except (ImportError, OSError, AttributeError):
        pass


def style(color: str, text: str) -> str:
    """Wrap *text* in ANSI style codes unless ``NO_COLOR`` is set or stdout is not a TTY."""
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return text
    enable_windows_ansi()
    prefix = _ANSI_CODES.get(color, "")
    return f"{prefix}{text}{_ANSI_CODES['reset']}" if prefix else text


def hide_cursor() -> None:
    if is_interactive_tty():
        sys.stdout.write("\033[?25l")
        sys.stdout.flush()


def show_cursor() -> None:
    if is_interactive_tty():
        sys.stdout.write("\033[?25h")
        sys.stdout.flush()


def erase_lines(line_count: int) -> None:
    """Move cursor up *line_count* lines and clear each line in place."""
    if not is_interactive_tty() or line_count <= 0:
        return
    for _ in range(line_count):
        sys.stdout.write("\033[1A\r\033[K")
    sys.stdout.flush()


def read_key() -> Optional[str]:
    """Read a single logical navigation key ('up'/'down'/'left'/'right'/'space'/'enter'/'esc')."""
    if sys.platform.startswith("win") and HAS_MSVCRT and is_interactive_tty():
        return _read_windows_key()
    if HAS_TERMIOS and is_interactive_tty():
        return _read_unix_key()
    return _read_fallback_line()


def _read_windows_key() -> Optional[str]:
    key = msvcrt.getch()
    if key in (b"\x00", b"\xe0"):
        return _WIN_ARROW_MAP.get(msvcrt.getch())
    if key == b" ":
        return "space"
    if key in (b"\r", b"\n"):
        return "enter"
    if key == b"\x1b":
        return "esc"
    if key == b"\x03":
        raise KeyboardInterrupt
    return None


def _read_unix_key() -> Optional[str]:
    fd = sys.stdin.fileno()
    old_attrs = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == "\x03":
            raise KeyboardInterrupt
        if ch == "\x04":
            raise EOFError
        if ch == " ":
            return "space"
        if ch in ("\r", "\n"):
            return "enter"
        if ch == "\x1b":
            if select.select([sys.stdin], [], [], 0.04)[0]:
                seq1 = sys.stdin.read(1)
                if seq1 == "[" and select.select([sys.stdin], [], [], 0.04)[0]:
                    seq2 = sys.stdin.read(1)
                    return _UNIX_ARROW_MAP.get(seq2, "esc")
            return "esc"
        return None
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)


def _read_fallback_line() -> Optional[str]:
    raw = input().strip().lower()
    mapping = {
        "u": "up",
        "up": "up",
        "d": "down",
        "down": "down",
        "l": "left",
        "left": "left",
        "y": "left",
        "yes": "left",
        "r": "right",
        "right": "right",
        "n": "right",
        "no": "right",
        "s": "space",
        "space": "space",
        "": "enter",
        "enter": "enter",
        "q": "esc",
        "esc": "esc",
    }
    return mapping.get(raw)
