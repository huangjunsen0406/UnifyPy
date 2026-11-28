#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Inline arrow-key single/multi-select menu without wiping terminal scrollback."""

import sys
from typing import List, Optional, Sequence, Set, Tuple

from .terminal_keys import (
    enable_windows_ansi,
    erase_lines,
    hide_cursor,
    is_interactive_tty,
    read_key,
    show_cursor,
    style,
)


class InteractiveMenu:
    """Render inline single-choice or multi-choice selector menus."""

    def __init__(self):
        self.selected_items: Set[str] = set()
        self.current_index: int = 0

    def show_menu(
        self,
        title: str,
        items: Sequence[Tuple[str, str]],
        selected_items: Optional[Sequence[str]] = None,
    ) -> List[str]:
        """Display an inline multi-select menu; return chosen item keys in display order."""
        if not items:
            return []

        self.selected_items = set(selected_items or ())
        self.current_index = 0

        if not is_interactive_tty():
            return [key for key, _ in items if key in self.selected_items]

        confirmed = self._run_inline_loop(title, items, multi_select=True)
        if not confirmed:
            return []
        return [key for key, _ in items if key in self.selected_items]

    def show_single_choice_menu(
        self,
        title: str,
        items: Sequence[Tuple[str, str]],
        default_key: Optional[str] = None,
    ) -> Optional[str]:
        """Display an inline single-select menu; return chosen key or ``None`` on ESC."""
        if not items:
            return None

        self.current_index = 0
        if default_key:
            for idx, (key, _) in enumerate(items):
                if key == default_key:
                    self.current_index = idx
                    break

        if not is_interactive_tty():
            return items[self.current_index][0]

        confirmed = self._run_inline_loop(title, items, multi_select=False)
        if not confirmed:
            return None
        return items[self.current_index][0]

    def _run_inline_loop(
        self,
        title: str,
        items: Sequence[Tuple[str, str]],
        *,
        multi_select: bool,
    ) -> bool:
        enable_windows_ansi()
        hide_cursor()
        rendered_lines = 0

        hint = (
            "(↑/↓ 移动, Space 勾选, Enter 确认, ESC 取消)"
            if multi_select
            else "(↑/↓ 移动, Enter 确认, ESC 取消)"
        )

        try:
            while True:
                if rendered_lines:
                    erase_lines(rendered_lines)

                lines = [f"{style('cyan', '?')} {style('bold', title)} {style('gray', hint)}"]
                for idx, (key, desc) in enumerate(items):
                    lines.append(self._format_row(idx, key, desc, multi_select=multi_select))

                sys.stdout.write("\n".join(lines) + "\n")
                sys.stdout.flush()
                rendered_lines = len(lines)

                key = read_key()
                if key == "up":
                    self.current_index = (self.current_index - 1) % len(items)
                elif key == "down":
                    self.current_index = (self.current_index + 1) % len(items)
                elif key == "space" and multi_select:
                    active_key = items[self.current_index][0]
                    if active_key in self.selected_items:
                        self.selected_items.remove(active_key)
                    else:
                        self.selected_items.add(active_key)
                elif key == "enter":
                    erase_lines(rendered_lines)
                    return True
                elif key == "esc":
                    erase_lines(rendered_lines)
                    return False
        finally:
            show_cursor()

    def _format_row(
        self, idx: int, key: str, desc: str, *, multi_select: bool
    ) -> str:
        is_active = idx == self.current_index
        pointer = style("cyan", "❯") if is_active else " "

        if multi_select:
            marker = (
                style("green", "[✓]") if key in self.selected_items else style("gray", "[ ]")
            )
        else:
            marker = style("green", "●") if is_active else style("gray", "○")

        label = style("bold", desc) if is_active else desc
        return f"  {pointer} {marker} {label}"
