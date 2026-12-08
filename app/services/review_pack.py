"""Guest review pack: pick approved outputs of ONE guest, render PDF, store it, sign a link.

Hard rules enforced here (not only by convention) - each one has a dedicated test:
  1. only ip_outputs rows with review_status == "approved" are rendered;
  2. only rows whose guest_code is the pack guest are rendered - another guest's or a third
     party's text can never enter the document;
  3. a changes_requested result moves each named output back to draft, bumps its version and
     stores the note as rework_note; rejected is only recorded - the ticket asks no status
     change for it, so its outputs keep review_status and version;
  4. ip_outputs.guest_confirmed (of every guest in the project) flips to true only when EVERY
     active guest of the project has a latest result of "confirmed";
  5. the generated object is stored and only a signed link is returned - nothing is sent
     anywhere: this module imports no mail/sms/push client and calls no HTTP client.
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ip import GUEST_RESULTS, GuestConfirmation, GuestReviewPack, IpGuest, IpOutput, IpProject
from app.services import clock
from app.services.docs_render import render_outputs
from app.services.pdf_builder import build_pack_pdf, page_count, pdf_text
from app.storage.base import ObjectStorage

log = logging.getLogger("app.review_pack")

SIGNED_URL_TTL_SECONDS = 3600


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class ValidationError(Exception):
    pass


def load_project(db: Session, org_id: uuid.UUID, project_id: uuid.UUID) -> IpProject:
    project = db.scalars(
        select(IpProject).where(
            IpProject.id == project_id, IpProject.org_id == org_id, IpProject.deleted_at.is_(None)
        )
    ).first()
    if project is None:
        raise NotFound(f"project {project_id} not found")
    return project


def load_guest(db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_id: uuid.UUID) -> IpGuest:
    guest = db.scalars(
        select(IpGuest).where(
            IpGuest.id == guest_id,
            IpGuest.project_id == project_id,
            IpGuest.org_id == org_id,
            IpGuest.deleted_at.is_(None),
        )
    ).first()
    if guest is None:
        raise NotFound(f"guest {guest_id} not found in project {project_id}")
    return guest


def active_guests(db: Session, org_id: uuid.UUID, project_id: uuid.UUID) -> list[IpGuest]:
    stmt = (
        select(IpGuest)
        .where(
            IpGuest.project_id == project_id,
            IpGuest.org_id == org_id,
            IpGuest.deleted_at.is_(None),
        )
        .order_by(IpGuest.sort_order, IpGuest.guest_code)
    )
    return list(db.scalars(stmt))


def guest_outputs(
    db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_code: str
) -> list[IpOutput]:
    return list(
        db.scalars(
            select(IpOutput)
            .where(
                IpOutput.project_id == project_id,
                IpOutput.org_id == org_id,
                IpOutput.guest_code == guest_code,
                IpOutput.deleted_at.is_(None),
            )
            .order_by(IpOutput.kind, IpOutput.title)
        )
    )


def select_guest_outputs(db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_code: str):
    """The ONLY rows a pack may render: this guest's rows AND review_status == "approved"."""
    stmt = (
        select(IpOutput)
        .where(
            IpOutput.org_id == org_id,
            IpOutput.project_id == project_id,
            IpOutput.guest_code == guest_code,
            IpOutput.review_status == "approved",
            IpOutput.deleted_at.is_(None),
        )
        .order_by(IpOutput.kind, IpOutput.title)
    )
    return list(db.scalars(stmt))


def canonical_sha256(pdf_bytes: bytes) -> str:
    """Digest of the stored bytes; with a pinned SOURCE_DATE_EPOCH equal runs give equal bytes."""
    return hashlib.sha256(pdf_bytes).hexdigest()


def pack_download_url(key: str, link_url: str, org_id: uuid.UUID, ttl_seconds: int) -> str:
    """Public download route that re-signs the stored object (relative to the API root)."""
    query = link_url.split("?", 1)[1] if "?" in link_url else ""
    return f"/api/ip/guest-review-packs/download?org_id={org_id}&{query}" if query else ""


def generate_pack(
    db: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    created_by: uuid.UUID,
    project_id: uuid.UUID,
    guest_id: uuid.UUID,
    storage: ObjectStorage,
    ttl_seconds: int = SIGNED_URL_TTL_SECONDS,
    now: datetime | None = None,
) -> tuple[GuestReviewPack, str]:
    """Build the pack for one guest. Returns (pack row, signed download link)."""
    project = load_project(db, org_id, project_id)
    guest = load_guest(db, org_id, project_id, guest_id)

    outputs = select_guest_outputs(db, org_id, project_id, guest.guest_code)
    if not outputs:
        raise Conflict(
            "no approved outputs for this guest; a pack is built only from approved outputs"
        )

    generated_at = now or clock.utcnow()
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)

    doc = render_outputs(outputs)
    pdf_bytes = build_pack_pdf(
        doc,
        project_title=project.title,
        guest_name=guest.guest_display_name,
        generated_at=generated_at,
    )
    day = generated_at.strftime("%Y%m%d")
    key = f"ip/guest-review-packs/{project_id}/{day}/{guest_id}.pdf"  # org prefix from storage
    stored = storage.put(key, pdf_bytes, "application/pdf")
    link = storage.sign(key, ttl_seconds)
    expires_at = datetime.fromtimestamp(link.expires_at, tz=timezone.utc)

    pack = GuestReviewPack(
        org_id=org_id,
        site_id=site_id,
        created_by=created_by,
        project_id=project_id,
        guest_id=guest_id,
        storage_key=stored.key,
        page_count=page_count(pdf_bytes),
        size_bytes=stored.size_bytes,
        sha256=canonical_sha256(pdf_bytes),
        output_ids=doc.output_ids,
        generated_at=generated_at,
        expires_at=expires_at,
    )
    db.add(pack)
    db.flush()
    log.info(
        "pack generated project=%s guest=%s pages=%s bytes=%s key=%s",
        project_id, guest_id, pack.page_count, stored.size_bytes, key,
    )
    return pack, pack_download_url(stored.key, link.url, org_id, ttl_seconds)


def _resolve_items(
    db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_code: str, items: list[str]
) -> list[IpOutput]:
    """Items may be ip_outputs ids, kinds or titles, but only for THIS guest. Unknown -> 422."""
    rows = guest_outputs(db, org_id, project_id, guest_code)
    by_id = {str(r.id): r for r in rows}
    by_kind: dict[str, list[IpOutput]] = {}
    by_title: dict[str, list[IpOutput]] = {}
    for r in rows:
        by_kind.setdefault(r.kind, []).append(r)
        by_title.setdefault(r.title, []).append(r)
    resolved: dict[str, IpOutput] = {}
    unknown: list[str] = []
    for item in items:
        if item in by_id:
            resolved[str(by_id[item].id)] = by_id[item]
        elif item in by_kind:
            for r in by_kind[item]:
                resolved[str(r.id)] = r
        elif item in by_title:
            for r in by_title[item]:
                resolved[str(r.id)] = r
        else:
            unknown.append(item)
    if unknown:
        raise ValidationError(
            f"confirmed_items refers to items outside this guest's outputs: {unknown}"
        )
    return list(resolved.values())


def latest_results(
    db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_ids: list[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """Latest recorded result per guest (ordering: created_at, then id)."""
    if not guest_ids:
        return {}
    rows = db.execute(
        select(GuestConfirmation)
        .where(
            GuestConfirmation.project_id == project_id,
            GuestConfirmation.org_id == org_id,
            GuestConfirmation.guest_id.in_(guest_ids),
            GuestConfirmation.deleted_at.is_(None),
        )
        .order_by(GuestConfirmation.created_at, GuestConfirmation.id)
    ).scalars()
    latest: dict[uuid.UUID, str] = {}
    for row in rows:
        latest[row.guest_id] = row.result
    return latest


def register_result(
    db: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    created_by: uuid.UUID,
    project_id: uuid.UUID,
    guest_id: uuid.UUID,
    guest_display_name: str,
    result: str,
    confirmed_items: list[str],
    evidence_key: str | None,
    note: str,
) -> dict:
    """Record a guest result and apply the state machine described in the module docstring."""
    if result not in GUEST_RESULTS:
        raise ValidationError(f"result must be one of {GUEST_RESULTS}")
    load_project(db, org_id, project_id)
    guest = load_guest(db, org_id, project_id, guest_id)
    if guest_display_name.strip() != guest.guest_display_name:
        raise ValidationError("guest_display_name does not match the guest of this project")

    items = _resolve_items(db, org_id, project_id, guest.guest_code, sorted(set(confirmed_items)))
    if result in ("confirmed", "changes_requested") and not items:
        raise ValidationError(f"{result} requires at least one item")

    latest_pack = db.scalars(
        select(GuestReviewPack)
        .where(
            GuestReviewPack.project_id == project_id,
            GuestReviewPack.guest_id == guest_id,
            GuestReviewPack.deleted_at.is_(None),
        )
        .order_by(GuestReviewPack.created_at.desc())
        .limit(1)
    ).first()

    record = GuestConfirmation(
        org_id=org_id,
        site_id=site_id,
        created_by=created_by,
        project_id=project_id,
        guest_id=guest_id,
        pack_id=latest_pack.id if latest_pack else None,
        guest_display_name=guest.guest_display_name,
        result=result,
        confirmed_items=[str(i.id) for i in items],
        evidence_key=evidence_key,
        note=note or "",
    )
    db.add(record)

    reverted: list[str] = []
    if result == "changes_requested":
        # only changes_requested sends rows back for rework; rejected is recorded as-is
        for out in items or guest_outputs(db, org_id, project_id, guest.guest_code):
            out.review_status = "draft"
            out.body = {**out.body, "rework_note": note}
            out.version += 1
            out.guest_confirmed = False
            reverted.append(str(out.id))
    db.flush()
    flags = recompute_guest_confirmed(db, org_id=org_id, project_id=project_id)

    return {
        "confirmation_id": str(record.id),
        "guest_id": str(guest_id),
        "result": result,
        "reverted_output_ids": reverted,
        **flags,
    }


def recompute_guest_confirmed(db: Session, *, org_id: uuid.UUID, project_id: uuid.UUID) -> dict:
    """Same transaction as the recorded result: the project-wide gate is recomputed from scratch."""
    db.expire_all()
    guests = active_guests(db, org_id, project_id)
    latest = latest_results(db, org_id, project_id, [g.id for g in guests])
    confirmed_count = sum(1 for g in guests if latest.get(g.id) == "confirmed")
    all_confirmed = bool(guests) and confirmed_count == len(guests)
    confirmed_ids: list[str] = []
    rows = db.scalars(
        select(IpOutput).where(
            IpOutput.project_id == project_id,
            IpOutput.org_id == org_id,
            IpOutput.deleted_at.is_(None),
        )
    ).all()
    for out in rows:
        # every row is rewritten on every call, so a later change_request clears old flags too
        keep = bool(all_confirmed and out.review_status == "approved")
        out.guest_confirmed = keep
        if keep:
            confirmed_ids.append(str(out.id))
    db.flush()
    return {
        "project_guests": len(guests),
        "confirmed_guests": confirmed_count,
        "all_guests_confirmed": all_confirmed,
        "guest_confirmed_output_ids": confirmed_ids,
    }


def read_pack_text(
    db: Session, pack: GuestReviewPack, storage: ObjectStorage, now: int | None = None
) -> str:
    """Text layer of a stored pack (used by tests and evidence tooling); honours expiry."""
    link = storage.sign(pack.storage_key, SIGNED_URL_TTL_SECONDS, now=now)
    token = link.url.split("?", 1)[1]
    _, data = storage.open(token, now=now)
    return pdf_text(data)


def expiry_from(now: datetime, ttl_seconds: int = SIGNED_URL_TTL_SECONDS) -> datetime:
    return now + timedelta(seconds=ttl_seconds)
