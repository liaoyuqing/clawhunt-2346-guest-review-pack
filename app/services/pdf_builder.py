"""Deterministic guest review-pack PDF builder (fpdf2, fully offline).

Determinism rules:
  * every date rendered into the document comes from the explicit generated_at argument;
  * the fpdf2 creation timestamp is pinned to SOURCE_DATE_EPOCH and the trailer /ID is a
    constant, so two runs with the same input produce byte-identical files;
  * no images, and the only font is the bundled TTF (pdf_fonts) - nothing is downloaded.
The builder is the single place that knows about layout; tests assert on its text layer.
"""
from __future__ import annotations

import io
import os
from datetime import datetime, timezone

from fpdf import FPDF

from app.services import pdf_glyphs as g
from app.services.docs_render import RenderedDoc
from app.services.pdf_fonts import font_paths

PAGE_MARGIN_MM = 16.0
HEADER_MM = 30.0
FOOTER_MM = 18.0
SOURCE_DATE_EPOCH = "1735689600"  # 2025-01-01T00:00:00Z, pinned for reproducibility
PDF_FILE_ID = "23460000000000000000000000000001"  # fixed trailer /ID, 32 hex digits per entry


def pack_mark() -> str:
    """Header stamp that must appear on every page of a pack."""
    return g.label("pack_mark")


def _stamp(generated_at: datetime) -> str:
    """Generated-at stamp as printed in the header (UTC when the value is aware)."""
    if generated_at.tzinfo is not None:
        return generated_at.strftime("%Y-%m-%d %H:%M UTC")
    return generated_at.strftime("%Y-%m-%d %H:%M")


class _Pack(FPDF):
    """A4 portrait, header on every page: pack mark, project, generated-at, guest."""

    def __init__(self, project_title: str, guest_name: str, generated_at: datetime) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.project_title = project_title
        self.guest_name = guest_name
        self.generated_stamp = _stamp(generated_at)
        self.set_margins(PAGE_MARGIN_MM, HEADER_MM, PAGE_MARGIN_MM)
        self.set_auto_page_break(auto=True, margin=FOOTER_MM)
        regular, bold = font_paths()
        self.add_font("BaseSans", "", str(regular))
        self.add_font("BaseSans", "B", str(bold))
        self.set_title(f"{pack_mark()} {project_title}")
        self.set_author("ip-content-assistant")
        self.set_subject("guest review pack")
        # CreationDate (info dictionary) and the trailer /ID otherwise come from the wall clock
        # plus the running time; both are pinned so two runs on the same input are identical
        self.creation_date = datetime.fromtimestamp(int(SOURCE_DATE_EPOCH), tz=timezone.utc)
        self.file_id = lambda: f"<{PDF_FILE_ID}><{PDF_FILE_ID}>"

    def header(self) -> None:
        width = self.w - 2 * PAGE_MARGIN_MM
        self.set_font("BaseSans", "B", 9)
        self.set_text_color(18, 57, 92)
        self.set_xy(PAGE_MARGIN_MM, PAGE_MARGIN_MM - 6)
        self.cell(width * 0.62, 6, f"{pack_mark()} {g.label('separator')} {self.project_title}")
        self.set_font("BaseSans", "", 8.5)
        self.set_text_color(85, 85, 85)
        self.cell(width * 0.38, 6, f"{g.label('generated_at')} {self.generated_stamp}", align="R")
        self.set_xy(PAGE_MARGIN_MM, PAGE_MARGIN_MM - 1)
        self.set_font("BaseSans", "", 9)
        self.cell(width, 6, f"{g.label('guest')}{g.label('colon')} {self.guest_name}")
        self.set_draw_color(153, 153, 153)
        self.set_line_width(0.2)
        self.line(PAGE_MARGIN_MM, PAGE_MARGIN_MM + 6, self.w - PAGE_MARGIN_MM, PAGE_MARGIN_MM + 6)
        self.set_xy(PAGE_MARGIN_MM, HEADER_MM)

    def footer(self) -> None:
        width = self.w - 2 * PAGE_MARGIN_MM
        self.set_y(-12)
        self.set_font("BaseSans", "", 8)
        self.set_text_color(85, 85, 85)
        self.cell(width, 6, f"{g.label('page')} {self.page_no()} {g.label('page_unit')}", align="R")


def build_pack_pdf(
    doc_model: RenderedDoc,
    *,
    project_title: str,
    guest_name: str,
    generated_at: datetime,
) -> bytes:
    """Render the pack. Same input (blocks, project title, guest, generated_at) => same bytes."""
    previous = os.environ.get("SOURCE_DATE_EPOCH")
    os.environ["SOURCE_DATE_EPOCH"] = SOURCE_DATE_EPOCH
    try:
        pdf = _Pack(project_title, guest_name, generated_at)
        # second gate in the renderer itself: a row that is not approved never reaches the page
        blocks = [b for b in doc_model.blocks if b.status == "approved"]
        pdf.add_page()
        width = pdf.w - 2 * PAGE_MARGIN_MM
        pdf.set_font("BaseSans", "B", 15)
        pdf.set_text_color(18, 57, 92)
        pdf.multi_cell(width, 9, f"{g.label('pack_title')} {g.label('separator')} {guest_name}")
        pdf.ln(3)
        for block in blocks:
            if block.kind == "heading":
                pdf.ln(2.5)
                pdf.set_font("BaseSans", "B", 11.5)
                pdf.set_text_color(18, 57, 92)
                pdf.multi_cell(width, 7, block.text)
                pdf.ln(0.5)
            else:
                pdf.set_font("BaseSans", "", 10.5)
                pdf.set_text_color(34, 34, 34)
                pdf.multi_cell(width, 6.2, block.text)
        return bytes(pdf.output())
    finally:
        if previous is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
        else:
            os.environ["SOURCE_DATE_EPOCH"] = previous


def pdf_text(pdf_bytes: bytes) -> str:
    """Text layer of every page (tests, evidence driver and QA endpoint)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def page_count(pdf_bytes: bytes) -> int:
    from pypdf import PdfReader

    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)