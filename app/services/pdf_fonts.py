"""Bundled review-pack fonts (committed under app/assets/fonts, never fetched at run time)."""
from __future__ import annotations

from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


def font_paths() -> tuple[Path, Path]:
    """Regular and bold face of the bundled family."""
    regular = FONT_DIR / "BaseSans.ttf"
    bold = FONT_DIR / "BaseSans-Bold.ttf"
    for path in (regular, bold):
        if not path.is_file():
            raise FileNotFoundError(f"bundled font missing: {path.name}")
    return regular, bold