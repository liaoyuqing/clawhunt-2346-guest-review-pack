"""Template labels printed by the review pack.

Labels are plain Chinese strings: the bundled TrueType faces (app/assets/fonts) are embedded
as CID fonts by fpdf2, so the PDF carries a real text layer for them and the extracted text
equals the source text. Tests therefore assert on the text layer, character by character.
"""
from __future__ import annotations

LABELS: dict[str, str] = {
    "pack_mark": "待嘉宾确认稿",
    "generated_at": "生成时间",
    "guest": "嘉宾",
    "pack_title": "嘉宾确认包",
    "section_intro": "一、节目介绍",
    "section_timeline": "二、章节时间轴",
    "section_quotes": "三、入选金句",
    "section_subtitles": "四、切片字幕文本",
    "clip": "切片",
    "source": "出处",
    "hosts": "主创",
    "recording_date": "录制日期",
    "duration": "时长",
    "page": "第",
    "page_unit": "页",
    "separator": "｜",
    "colon": "：",
    "empty": "本次无该项目产出",
}


def label(key: str) -> str:
    """Template label by key."""
    try:
        return LABELS[key]
    except KeyError as exc:
        raise KeyError(f"unknown pdf label: {key}") from exc


def mark() -> str:
    """Bullet before a heading value or a quotation (kept inside the bundled font coverage)."""
    return "·"