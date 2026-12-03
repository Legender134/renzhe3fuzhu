"""Cross-OS CJK font discovery for visual OCR guard tests."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

FONT_ENV_VAR = "NINJA_TEST_FONT"

DEFAULT_CJK_FONT_CANDIDATES: tuple[Path, ...] = (
    # Windows native
    Path("C:/Windows/Fonts/msyh.ttc"),
    Path("C:/Windows/Fonts/msyh.ttf"),
    Path("C:/Windows/Fonts/simhei.ttf"),
    Path("C:/Windows/Fonts/simsun.ttc"),
    # WSL mounting Windows fonts
    Path("/mnt/c/Windows/Fonts/msyh.ttc"),
    Path("/mnt/c/Windows/Fonts/msyh.ttf"),
    Path("/mnt/c/Windows/Fonts/simhei.ttf"),
    # Linux system CJK fonts
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
    Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    Path("/usr/share/fonts/truetype/arphic/uming.ttc"),
)


def find_cjk_font(candidates: Iterable[Path] = DEFAULT_CJK_FONT_CANDIDATES) -> Path | None:
    """Locate a usable CJK TrueType/TTC font across Windows, WSL, and Linux.

    If ``NINJA_TEST_FONT`` is set and non-empty, only that explicit path is checked.
    """
    override = os.environ.get(FONT_ENV_VAR, "").strip()
    if override:
        path = Path(override)
        return path if path.is_file() else None
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def load_cjk_font(size: int = 28, *, required: bool = False):
    """Load a PIL ``ImageFont`` for CJK overlay rendering.

    When no font is available, raises ``FileNotFoundError`` if ``required=True``,
    otherwise skips the active pytest test cleanly.
    """
    from PIL import ImageFont

    font_path = find_cjk_font()
    if font_path is None:
        message = f"CJK test font unavailable (set {FONT_ENV_VAR} to a valid .ttc/.ttf path)"
        if required:
            raise FileNotFoundError(message)
        import pytest

        pytest.skip(message)
    return ImageFont.truetype(str(font_path), size)
