"""Flatten approved ip_outputs rows into ordered PDF blocks.

The caller (review_pack service) hands in exactly the approved rows owned by ONE guest, so
nothing else can reach the document. Section titles are template labels from pdf_glyphs; every
value (times, captions, quotations, durations) comes from the row payload.

The ticket names four content classes for the pack: program intro, chapter timeline, selected
quotations and clip subtitles. One approved row of a given kind renders that class' section; a
class with no approved row is absent from the pack (the section is not printed at all, the
remaining classes are unaffected); an approved row whose payload list is empty still prints its
section heading plus the "no item" marker, so a reviewer can tell it apart from a missing class.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.models.ip import IpOutput
from app.services import pdf_glyphs as g


@dataclass
class Block:
    kind: str  # heading | paragraph
    text: str
    status: str = "approved"  # carried through so the renderer can gate on it a second time


@dataclass
class RenderedDoc:
    blocks: list[Block] = field(default_factory=list)
    output_ids: list[str] = field(default_factory=list)

    def add(self, kind: str, text: str, status: str = "approved") -> None:
        cleaned = " ".join(str(text).split())
        if cleaned:
            self.blocks.append(Block(kind=kind, text=cleaned, status=status))


def section_title(key: str, title: str | None = None) -> str:
    """Section heading: template label, then the row title after the separator mark."""
    base = g.label(key)
    if title:
        return f"{base} {g.mark()} {title}"
    return base


def _line(label_key: str, value: str) -> str:
    return f"{g.label(label_key)}{g.label('colon')} {value}"


def _empty(doc: RenderedDoc) -> None:
    """Marker for an approved row whose payload list carries no item."""
    doc.add("paragraph", g.label("empty"))


def _program_intro(doc: RenderedDoc, out: IpOutput) -> None:
    doc.add("heading", section_title("section_intro", out.title))
    body = out.body or {}
    lines = []
    if body.get("summary"):
        lines.append(body["summary"])
    pairs = (
        ("hosts", "hosts"),
        ("recording_date", "recording_date"),
        ("duration", "duration"),
    )
    for key, label_key in pairs:
        value = body.get(key)
        if value:
            lines.append(_line(label_key, value))
    if not lines:
        _empty(doc)
        return
    for line in lines:
        doc.add("paragraph", line)


def _chapter_timeline(doc: RenderedDoc, out: IpOutput) -> None:
    doc.add("heading", section_title("section_timeline", out.title))
    rows = (out.body or {}).get("chapters") or []
    if not rows:
        _empty(doc)
        return
    for row in rows:
        ts = row.get("ts", "--:--")
        doc.add("paragraph", f"{ts}  {row.get('title', '')}")


def _selected_quotations(doc: RenderedDoc, out: IpOutput) -> None:
    doc.add("heading", section_title("section_quotes", out.title))
    rows = (out.body or {}).get("quotes") or []
    if not rows:
        _empty(doc)
        return
    for row in rows:
        doc.add("paragraph", f"{g.mark()} {row.get('text', '')}")
        source = row.get("source") or ""
        if source:
            doc.add("paragraph", _line("source", source))


def _clip_subtitles(doc: RenderedDoc, out: IpOutput) -> None:
    doc.add("heading", section_title("section_subtitles", out.title))
    rows = (out.body or {}).get("slides") or []
    if not rows:
        _empty(doc)
        return
    for row in rows:
        head = f"{g.label('clip')} {row.get('idx', '')}{g.label('colon')} {row.get('title', '')}"
        doc.add("heading", head)
        for line in row.get("subtitles") or []:
            doc.add("paragraph", f"[{line.get('t', '')}] {line.get('text', '')}")


RENDERERS = {
    "program_intro": _program_intro,
    "chapter_timeline": _chapter_timeline,
    "selected_quotations": _selected_quotations,
    "clip_subtitles": _clip_subtitles,
}


def render_outputs(outputs: list[IpOutput]) -> RenderedDoc:
    """Flatten outputs into blocks: kind order (intro, timeline, quotes, subtitles), then title."""
    order = {kind: i for i, kind in enumerate(RENDERERS)}
    doc = RenderedDoc()
    for out in sorted(outputs, key=lambda o: (order.get(o.kind, 99), o.title)):
        if out.review_status != "approved":  # defence in depth: the caller already filtered
            continue
        RENDERERS[out.kind](doc, out)
        doc.output_ids.append(str(out.id))
    return doc
