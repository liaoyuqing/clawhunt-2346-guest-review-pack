"""guest review packs and guest confirmations (ticket 2346)

Revision ID: 0001_guest_review
Revises:
Create Date: 2026-12-08 00:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_guest_review"
down_revision = None
branch_labels = None
depends_on = None

AUDIT = (
    sa.Column("org_id", sa.Uuid(), nullable=False),
    sa.Column("site_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    sa.Column("created_by", sa.Uuid(), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
)


def _audit_indexes(table: str) -> None:
    op.create_index(f"ix_{table}_org_id", table, ["org_id"])
    op.create_index(f"ix_{table}_site_id", table, ["site_id"])


def upgrade() -> None:
    op.create_table(
        "ip_projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        *AUDIT,
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ip_projects"),
    )
    _audit_indexes("ip_projects")

    op.create_table(
        "ip_guests",
        sa.Column("id", sa.Uuid(), nullable=False),
        *AUDIT,
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("guest_code", sa.String(length=64), nullable=False),
        sa.Column("guest_display_name", sa.String(length=120), nullable=False),
        sa.Column("guest_email", sa.String(length=200), nullable=True),
        sa.Column("guest_phone", sa.String(length=40), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["ip_projects.id"], name="fk_ip_guests_project_id_ip_projects", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_ip_guests"),
    )
    _audit_indexes("ip_guests")
    op.create_index("ix_ip_guests_project_id", "ip_guests", ["project_id"])
    op.create_index(
        "uq_ip_guests_project_code_active",
        "ip_guests",
        ["project_id", "guest_code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "ip_outputs",
        sa.Column("id", sa.Uuid(), nullable=False),
        *AUDIT,
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("guest_code", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("guest_confirmed", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('program_intro','chapter_timeline','selected_quotations','clip_subtitles')",
            name="ck_ip_outputs_kind_allowed",
        ),
        sa.CheckConstraint(
            "review_status IN ('draft','pending_guest','approved')",
            name="ck_ip_outputs_review_status_allowed",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["ip_projects.id"], name="fk_ip_outputs_project_id_ip_projects", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_ip_outputs"),
    )
    _audit_indexes("ip_outputs")
    op.create_index("ix_ip_outputs_project_id", "ip_outputs", ["project_id"])
    op.create_index("ix_ip_outputs_project_kind", "ip_outputs", ["project_id", "kind"])
    op.create_index("ix_ip_outputs_project_guest", "ip_outputs", ["project_id", "guest_code"])

    op.create_table(
        "guest_review_packs",
        sa.Column("id", sa.Uuid(), nullable=False),
        *AUDIT,
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=400), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("output_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["ip_projects.id"], name="fk_guest_review_packs_project_id_ip_projects", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["guest_id"], ["ip_guests.id"], name="fk_guest_review_packs_guest_id_ip_guests", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_guest_review_packs"),
    )
    _audit_indexes("guest_review_packs")
    op.create_index("ix_guest_review_packs_project_id", "guest_review_packs", ["project_id"])
    op.create_index("ix_guest_review_packs_guest_id", "guest_review_packs", ["guest_id"])

    op.create_table(
        "guest_confirmations",
        sa.Column("id", sa.Uuid(), nullable=False),
        *AUDIT,
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("pack_id", sa.Uuid(), nullable=True),
        sa.Column("guest_display_name", sa.String(length=120), nullable=False),
        sa.Column("result", sa.String(length=32), nullable=False),
        sa.Column("confirmed_items", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence_key", sa.String(length=400), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "result IN ('confirmed','changes_requested','rejected')",
            name="ck_guest_confirmations_result_allowed",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(confirmed_items) = 'array'",
            name="ck_guest_confirmations_confirmed_items_is_array",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["ip_projects.id"], name="fk_guest_confirmations_project_id_ip_projects", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["guest_id"], ["ip_guests.id"], name="fk_guest_confirmations_guest_id_ip_guests", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pack_id"], ["guest_review_packs.id"], name="fk_guest_confirmations_pack_id_guest_review_packs", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_guest_confirmations"),
    )
    _audit_indexes("guest_confirmations")
    op.create_index("ix_guest_confirmations_project_id", "guest_confirmations", ["project_id"])
    op.create_index("ix_guest_confirmations_guest_id", "guest_confirmations", ["guest_id"])
    op.create_index("ix_guest_confirmations_project_guest", "guest_confirmations", ["project_id", "guest_id"])


def downgrade() -> None:
    op.drop_table("guest_confirmations")
    op.drop_table("guest_review_packs")
    op.drop_table("ip_outputs")
    op.drop_table("ip_guests")
    op.drop_table("ip_projects")