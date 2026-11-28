#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Adapter turning (message, level) callbacks into ProgressManager calls."""

from typing import Callable


class ProgressCallbackFactory:
    """Build level-aware progress callbacks without duplicating prefixes."""

    @staticmethod
    def create_callback(
        progress_manager,
        verbose: bool = False,
    ) -> Callable[[str, str], None]:
        def progress_callback(message: str, level: str = "info") -> None:
            if progress_manager is None:
                return
            if level in ("warning", "error"):
                progress_manager.warning(message)
                return
            if not verbose:
                return
            progress_manager.info(message)

        return progress_callback
