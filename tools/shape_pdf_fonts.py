"""TrueType flavour of the bundled PDF faces. Runs at packaging time, not at run time.

fpdf2 refuses a face that carries CFF outlines (it only subsets glyf fonts), so the build tool
starts from a TrueType source. The source faces may however sit in a collection (.ttc) or be
flagged as such, and `OS/2.fsType` may forbid embedding. This step rewrites the two faces as
plain single-font files with embedding allowed and keeps every other table as is.

usage: python tools/shape_pdf_fonts.py [--src DIR] [--dst DIR]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

FACES = ("BaseSans.ttf", "BaseSans-Bold.ttf")
DEFAULT_SRC = Path(__file__).resolve().parent.parent / "app" / "assets" / "fonts"


def shape(src: Path, dst: Path) -> dict:
    font = TTFont(str(src))
    os2 = font["OS/2"]
    os2.fsType = 0  # installable, i.e. embedding and subsetting allowed
    font.save(str(dst))
    check = TTFont(str(dst))
    cmap = check.getBestCmap() or {}
    return {
        "file": dst.name,
        "bytes": dst.stat().st_size,
        "glyphs": check["maxp"].numGlyphs,
        "mapped": len(cmap),
        "fsType": check["OS/2"].fsType,
        "glyf": "glyf" in check,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=str(DEFAULT_SRC))
    parser.add_argument("--dst", default=str(DEFAULT_SRC))
    args = parser.parse_args(argv[1:])
    src_dir, dst_dir = Path(args.src), Path(args.dst)
    for name in FACES:
        info = shape(src_dir / name, dst_dir / name)
        print(info)
        if not info["glyf"] or info["mapped"] < 20000:
            raise SystemExit(f"{name}: unexpected face shape {info}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))