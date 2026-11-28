#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Interactive text and confirmation prompts for the configuration wizard."""

import sys

from .terminal_keys import (
    hide_cursor,
    is_interactive_tty,
    read_key,
    show_cursor,
    style,
)


class InputHandler:
    """Prompt helpers with unified minimalist formatting."""

    @classmethod
    def _color(cls, color: str, text: str) -> str:
        return style(color, text)

    @classmethod
    def info(cls, message: str) -> None:
        print(f"  {style('cyan', '•')} {style('gray', message)}")

    @classmethod
    def success(cls, message: str) -> None:
        print(f"  {style('green', '✓')} {message}")

    @classmethod
    def warning(cls, message: str) -> None:
        print(f"  {style('yellow', '!')} {style('yellow', message)}")

    @classmethod
    def error(cls, message: str) -> None:
        print(f"  {style('red', '✗')} {message}")

    @classmethod
    def text(
        cls,
        prompt: str,
        default: str = "",
        required: bool = False,
        help_text: str = "",
    ) -> str:
        """Prompt for a single-line string value (supports '?' for inline help)."""
        while True:
            label = f"{style('cyan', '?')} {style('bold', prompt)}"
            if default:
                label += f" {style('gray', f'({default})')}"
            label += f" {style('gray', '›')} "

            value = input(label).strip()
            if value in ("?", "？") and help_text:
                cls.info(help_text)
                continue
            if not value and default:
                return default
            if required and not value:
                cls.error("此项不能为空")
                continue
            return value

    @classmethod
    def confirm(
        cls,
        prompt: str,
        default: bool = True,
        help_text: str = "",
    ) -> bool:
        """Prompt for a Yes/No boolean (arrow keys in TTY, line input in non-TTY)."""
        if not is_interactive_tty():
            suffix = "[Y/n]" if default else "[y/N]"
            raw = input(f"? {prompt} {suffix}: ").strip().lower()
            if not raw:
                return default
            return raw in ("y", "yes", "true", "1")

        current_choice = default
        hide_cursor()
        try:
            while True:
                yes_token = (
                    style("green", "● Yes") if current_choice else style("gray", "○ yes")
                )
                no_token = (
                    style("green", "● No") if not current_choice else style("gray", "○ no")
                )
                line = (
                    f"\r\033[K{style('cyan', '?')} {style('bold', prompt)} "
                    f"{style('gray', '›')} {yes_token} / {no_token} "
                    f"{style('gray', '(←/→ 切换, Enter 确认)')}"
                )
                sys.stdout.write(line)
                sys.stdout.flush()

                key = read_key()
                if key == "left":
                    current_choice = True
                elif key == "right":
                    current_choice = False
                elif key == "space":
                    current_choice = not current_choice
                elif key == "enter":
                    final_label = "Yes" if current_choice else "No"
                    sys.stdout.write(
                        f"\r\033[K{style('green', '✓')} {prompt}: {style('cyan', final_label)}\n"
                    )
                    sys.stdout.flush()
                    return current_choice
                elif key == "esc":
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                    return default
        finally:
            show_cursor()
