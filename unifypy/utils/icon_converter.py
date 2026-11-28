#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Cross-platform application icon conversion (PNG -> ICO via Pillow, PNG -> ICNS via macOS sips/iconutil)."""

import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional

from unifypy.core import logutil
from unifypy.utils.paths import resolve_against_project

from .command_runner import get_subprocess_encoding

_ICONSET_SIZES = (16, 32, 64, 128, 256, 512, 1024)
_ICO_SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


class IconConverter:
    """Convert source icons into host platform native formats (.ico / .icns / .png)."""

    def __init__(
        self,
        verbose: bool = False,
        progress_callback: Optional[Callable[[str, str], None]] = None,
    ):
        self.verbose: bool = verbose
        self.progress_callback = progress_callback

    def _emit_info(self, message: str) -> None:
        if self.progress_callback:
            self.progress_callback(message, "info")
        elif self.verbose:
            logutil.info(message)

    def ensure_icon_format(
        self, icon_path: str, target_format: str, project_dir: Path
    ) -> Optional[str]:
        if not icon_path:
            return None

        source_path = resolve_against_project(icon_path, project_dir)
        if not source_path.is_file():
            logutil.warn(f"图标文件不存在: {source_path}")
            return None

        current_ext = source_path.suffix.lower()
        fmt_lower = target_format.lower()
        if current_ext == f".{fmt_lower}":
            return str(source_path)

        if fmt_lower == "ico":
            ico_path = source_path.with_suffix(".ico")
            if self._convert_to_ico(source_path, ico_path):
                return str(ico_path)

        if fmt_lower == "icns" and current_ext == ".png":
            icns_path = source_path.with_suffix(".icns")
            if self._convert_png_to_icns(source_path, icns_path):
                return str(icns_path)

        return str(source_path)

    def _convert_to_ico(self, source_path: Path, ico_path: Path) -> bool:
        """Convert PNG/JPEG/BMP/WebP image into a multi-resolution Windows .ico via Pillow."""
        try:
            from PIL import Image
        except ImportError:
            logutil.warn("未安装 Pillow，无法将图标自动转换为 .ico 格式")
            return False

        try:
            with Image.open(source_path) as img:
                rgba = img.convert("RGBA")
                rgba.save(ico_path, format="ICO", sizes=_ICO_SIZES)
            self._emit_info(f"图标已转换: {source_path.name} -> {ico_path.name}")
            return True
        except Exception as exc:
            logutil.warn(f"ICO 图标转换失败 ({source_path.name}): {exc}")
            return False

    def _convert_png_to_icns(self, png_path: Path, icns_path: Path) -> bool:
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                iconset_dir = Path(temp_dir) / "icon.iconset"
                iconset_dir.mkdir()

                for size in _ICONSET_SIZES:
                    std_icon = iconset_dir / f"icon_{size}x{size}.png"
                    if not self._resize_with_sips(png_path, std_icon, size):
                        return False
                    if size < 1024:
                        retina_icon = iconset_dir / f"icon_{size}x{size}@2x.png"
                        self._resize_with_sips(png_path, retina_icon, size * 2)

                result = subprocess.run(
                    ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(icns_path)],
                    capture_output=True,
                    text=True,
                    encoding=get_subprocess_encoding(),
                    errors="replace",
                    check=False,
                )
                if result.returncode == 0:
                    self._emit_info(f"图标已转换: {png_path.name} -> {icns_path.name}")
                    return True
                logutil.warn(f"iconutil 转换失败: {result.stderr.strip()}")
                return False
        except OSError as exc:
            logutil.warn(f"图标转换失败: {exc}")
            return False

    @staticmethod
    def _resize_with_sips(source: Path, target: Path, size: int) -> bool:
        try:
            result = subprocess.run(
                ["sips", "-z", str(size), str(size), str(source), "--out", str(target)],
                capture_output=True,
                encoding=get_subprocess_encoding(),
                errors="replace",
                check=False,
            )
            return result.returncode == 0
        except OSError:
            return False
