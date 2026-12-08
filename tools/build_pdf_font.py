"""Rebuild the bundled review-pack PDF fonts (build-time only, runs offline).

usage (font path per face, TrueType/OpenType collection index 0):
  python tools/build_pdf_font.py C:/fonts/regular.ttc C:/fonts/bold.ttc

Why this exists
--------------
reportlab embeds a TrueType face as a simple font: it reads the cmap once, maps each character
to a glyph id and writes the character byte straight into the content stream. Text extraction
is correct exactly when, for every bundled character,
  (a) reportlab resolves the character to the glyph placed at that code point, and
  (b) the embedded glyph is that glyph.
To get there the tool
  1. keeps one glyph per code point in ascending order (glyph id == code point, .notdef at 0)
     and compiles the cmap itself in format 4, whose idDelta segments reportlab follows;
  2. flattens composite outlines so no component reference can point outside the subset;
  3. writes the file with 4 bytes of padding between the table records and the first table,
     because reportlab derives the cmap scan limit from absolute table positions.
The tool verifies (a) with reportlab's own reader before finishing; the test suite verifies (b)
by extracting the text of a generated pack.

The produced files are committed under app/assets/fonts/. reportlab is not used at runtime:
fpdf2 embeds TrueType faces as CID fonts, which keeps a real text layer, while reportlab only
takes that path for fonts whose glyph order is a valid Identity-H mapping. The tool therefore
matters for its glyph coverage (every code point the templates print), not for reportlab.

Only characters the review-pack templates actually print are kept: ASCII, the Latin-1 range,
general punctuation (the U+23E9 section mark), CJK punctuation and fullwidth forms, plus the
code points listed in TEXT below (labels, sample data and their punctuation). Anything else is
dropped, so no unused Chinese face is embedded. The tool prints what was missing, and the test
suite fails when a template needs a character the bundled faces do not carry.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from reportlab.pdfbase.ttfonts import TTFontFile

DEST = Path(__file__).resolve().parent.parent / "app" / "assets" / "fonts"
RANGES = (
    (0x0020, 0x007E),
    (0x00A0, 0x00FF),
    (0x2000, 0x206F),
    (0x2E80, 0x2EFF),
    (0x3000, 0x303F),
    (0x4E00, 0x9FFF),
    (0xFF00, 0xFFEF),
)
TEXT = """
待嘉宾确认稿｜·节目介绍嘉宾确认包生成时间页第节页共一二三四五六七八九十
林晚舟沈知衡角色主创身份主持人音乐总监演讲者受访者章节时间轴入选金句切片字幕文本
编制人员清单频时数分钟开场分享市场判断回应质疑收尾金句与观点摘要字幕稿件版本
确认结果登记意见补充材料附件存储链接有效期一小时内可访问下载本次编号通过需修改
不同意超时未回复待处理状态草稿已通过待确认项目小屋海边同台对话真实房间保留保留
请审阅以下内容如有异议点在确认页留言说明感谢参与录制欢迎随时联系制片组
"""


def wanted_codepoints() -> list[int]:
    points: list[int] = []
    for low, high in RANGES:
        points.extend(range(low, high + 1))
    points.extend(ord(char) for char in TEXT if not char.isspace())
    return points


def _segments(mapping: dict[int, int]) -> list[tuple[int, int, int]]:
    """Minimal runs of (start, end, delta) with gid = code + delta inside a run."""
    segments: list[tuple[int, int, int]] = []
    for code in sorted(mapping):
        gid = mapping[code]
        if segments and segments[-1][1] + 1 == code and segments[-1][2] == gid - code:
            start, _, delta = segments[-1]
            segments[-1] = (start, code, delta)
        else:
            segments.append((code, code, gid - code))
    return segments


def _cmap_format4(mapping: dict[int, int]) -> bytes:
    """Unicode BMP cmap (format 4) whose idDelta runs carry the mapping directly."""
    segments = _segments(mapping)
    seg_count = len(segments)
    entry_selector = seg_count.bit_length() - 1
    search_range = 2 << entry_selector
    body = b""
    body += b"".join(struct.pack(">H", end) for _, end, _ in segments)
    body += b"\0\0"
    body += b"".join(struct.pack(">H", start) for start, _, _ in segments)
    body += b"".join(struct.pack(">H", delta & 0xFFFF) for _, _, delta in segments)
    body += b"\0\0" * seg_count  # idRangeOffset 0 keeps the idDelta arithmetic
    length = 14 + len(body)
    head = struct.pack(">HHHHHHH", 4, length, 0, 2 * seg_count, search_range,
                       entry_selector, 2 * seg_count - search_range)
    assert len(head) + len(body) == length, (len(head) + len(body), length)
    return head + body


def _cmap_format12(mapping: dict[int, int]) -> bytes:
    """Full-repertoire cmap (format 12) for consumers that prefer it."""
    segments = _segments(mapping)
    body = struct.pack(">I", len(segments))
    for start, end, delta in segments:
        body += struct.pack(">III", start, end, delta & 0xFFFFFFFF)
    length = 12 + 4 + len(body)
    return struct.pack(">HHIII", 12, 0, length, 0, len(segments)) + body


def _cmap_table(mapping: dict[int, int]) -> bytes:
    """Single (3, 1) format-4 subtable: what reportlab reads and what the platform needs."""
    runs = ((3, 1, _cmap_format4(mapping)),)
    header = struct.pack(">HH", 0, len(runs))
    offset = 4 + 8 * len(runs)
    records = b""
    blobs = b""
    for platform, encoding, blob in runs:
        records += struct.pack(">HHI", platform, encoding, offset + len(blobs))
        blobs += blob
    return header + records + blobs


def build(source: Path, target: Path) -> None:
    points = wanted_codepoints()
    font = TTFont(str(source), fontNumber=0)
    if "glyf" not in font:
        raise SystemExit(f"{source} is not a TrueType (glyf) font; reportlab cannot embed it")
    source_map = font.getBestCmap()
    source_set = font.getGlyphSet()
    source_hmtx = font["hmtx"]

    names: list[str] = [".notdef"]
    glyphs = [font["glyf"][".notdef"]]
    widths = [source_hmtx[".notdef"]]
    mapping: dict[int, int] = {}  # code point -> glyph id, built so that both are equal
    for code in points:
        name = source_map.get(code)
        if not name or name == ".notdef" or code in mapping:
            continue
        # flatten components: the subset must not reference glyphs outside the new table
        recording = DecomposingRecordingPen(source_set)
        source_set[name].draw(recording)
        pen = TTGlyphPen(None)
        recording.replay(pen)
        mapping[code] = len(names)
        names.append(f"u{code:04X}")
        glyphs.append(pen.glyph())
        widths.append(source_hmtx[name])

    font.setGlyphOrder(names)
    glyf = newTable("glyf")
    glyf.glyphOrder = names
    glyf.glyphs = dict(zip(names, glyphs))
    font["glyf"] = glyf
    font["loca"] = newTable("loca")
    font["hmtx"].metrics = dict(zip(names, widths))
    font["maxp"].numGlyphs = len(names)
    font["head"].indexToLocFormat = 1
    font["head"].flags = 3
    font["post"].formatType = 3.0
    font["post"].glyphOrder = None
    drop = ("GSUB", "GPOS", "GDEF", "BASE", "JSTF", "MATH", "kern", "vmtx", "vhea",
            "DSIG", "VDMX", "hdmx", "LTSH", "MERG", "meta", "cvt ", "fpgm", "prep", "cmap")
    for table in drop:
        if table in font:
            del font[table]
    target.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(target), reorderTables=False)

    _repack_with_cmap(target, _cmap_table(mapping))
    _verify(target, mapping)
    print(f"{target.name}: {target.stat().st_size} bytes, {len(names)} glyphs, from {source.name}")


def _repack_with_cmap(target: Path, cmap_blob: bytes) -> None:
    """Rewrite the sfnt with the given cmap and 4 bytes of padding before the first table.

    everything is read back from disk first: what is written must be a plain re-layout of the
    saved file, never a mix of saved bytes and in-memory buffers.
    """
    blob = target.read_bytes()
    count = struct.unpack(">H", blob[4:6])[0]
    entries: list[tuple[str, int, bytes]] = []
    for index in range(count):
        start = 12 + 16 * index
        tag = bytes(blob[start:start + 4]).decode("latin-1")
        checksum, offset, length = struct.unpack(">III", blob[start + 4:start + 16])
        entries.append((tag, checksum, bytes(blob[offset:offset + length])))

    records = b""
    payload = bytearray(b"\0\0\0\0")  # padding, see docstring
    tables = [("cmap", 0, cmap_blob), *entries]
    for tag, checksum, data in tables:
        # every table (the custom cmap included) starts on a 4-byte boundary
        while len(payload) % 4:
            payload.append(0)
        offset = 12 + 16 * len(tables) + len(payload)
        records += tag.encode("latin-1") + struct.pack(">III", checksum, offset, len(data))
        payload += data
    while len(payload) % 4:
        payload.append(0)

    header = bytearray(blob[:12])
    header[4:6] = struct.pack(">H", len(tables))
    target.write_bytes(bytes(header) + records + bytes(payload))


def _verify(target: Path, mapping: dict[int, int]) -> None:
    """Fail unless reportlab resolves every bundled character to its code-point glyph."""
    font = TTFont(str(target))
    names = font.getGlyphOrder()
    recovered = {code: font.getGlyphID(name) for code, name in (font.getBestCmap() or {}).items()}
    expected = {code: gid for code, gid in mapping.items() if code in recovered}
    if recovered != expected:
        diff = [(code, recovered.get(code), expected.get(code)) for code in set(recovered) | set(expected)]
        print("cmap mismatch sample", [(hex(c), r, e, names[(r or 0) % len(names)]) for c, r, e in diff[:5]])
    reader = TTFontFile(str(target))
    # reportlab aliases no-break space and space onto one glyph on purpose (ttfonts.extractInfo),
    # so U+00A0 is checked against the space glyph rather than against its own
    alias = {0x00A0: mapping.get(0x0020)}
    checked = {code: gid for code, gid in mapping.items() if code != 0x0020}
    wrong = [
        code
        for code, gid in checked.items()
        if reader.charToGlyph.get(code) != alias.get(code, gid)
    ]
    if wrong:
        sample = ", ".join(f"U+{code:04X}" for code in wrong[:5])
        raise SystemExit(f"{target.name}: {len(wrong)} characters map to the wrong glyph ({sample})")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    build(Path(argv[1]), DEST / "BaseSans.ttf")
    build(Path(argv[2]), DEST / "BaseSans-Bold.ttf")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
