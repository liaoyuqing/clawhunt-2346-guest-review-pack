"""IP domain tables owned by this ticket (project, guests, outputs, packs, confirmations)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, OrgScopedMixin

OUTPUT_KINDS = ("program_intro", "chapter_timeline", "selected_quotations", "clip_subtitles")
REVIEW_STATUSES = ("draft", "pending_guest", "approved")
GUEST_RESULTS = ("confirmed", "changes_requested", "rejected")

_ACTIVE = lambda: text("deleted_at IS NULL")  # noqa: E731 - small local helper


class IpProject(OrgScopedMixin, Base):
    __tablename__ = "ip_projects"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


def _active_where():
    return text("deleted_at IS NULL")


class IpGuest(OrgScopedMixin, Base):
    __tablename__ = "ip_guests"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ip_projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guest_code: Mapped[str] = mapped_column(String(64), nullable=False)
    guest_display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    guest_email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    guest_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        Index("uq_ip_guests_project_code_active", "project_id", "guest_code", unique=True,
              postgresql_where=_active_where()),
    )


class IpOutput(OrgScopedMixin, Base):
    __tablename__ = "ip_outputs"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ip_projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # An output belongs to exactly one guest code; the pack for guest G only ever renders G's row.
    guest_code: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # Structured payload rendered into the pack; the shape depends on kind (see services/docs_render).
    body: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    guest_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        CheckConstraint(
            "kind IN ('program_intro','chapter_timeline','selected_quotations','clip_subtitles')",
            name="kind_allowed",
        ),
        CheckConstraint(
            "review_status IN ('draft','pending_guest','approved')",
            name="review_status_allowed",
        ),
        Index("ix_ip_outputs_project_kind", "project_id", "kind"),
        Index("ix_ip_outputs_project_guest", "project_id", "guest_code"),
    )


class GuestReviewPack(OrgScopedMixin, Base):
    __tablename__ = "guest_review_packs"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ip_projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ip_guests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    storage_key: Mapped[str] = mapped_column(String(400), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    output_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GuestConfirmation(OrgScopedMixin, Base):
    __tablename__ = "guest_confirmations"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ip_projects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ip_guests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    pack_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("guest_review_packs.id", ondelete="SET NULL"), nullable=True
    )
    guest_display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    confirmed_items: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evidence_key: Mapped[str | None] = mapped_column(String(400), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    __table_args__ = (
        CheckConstraint(
            "result IN ('confirmed','changes_requested','rejected')",
            name="result_allowed",
        ),
        CheckConstraint(
            "jsonb_typeof(confirmed_items) = 'array'",
            name="confirmed_items_is_array",
        ),
        Index("ix_guest_confirmations_project_guest", "project_id", "guest_id"),
    )
