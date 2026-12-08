"""Guest review pack + guest confirmation endpoints.

Routes (mounted under /api/ip):
  POST /projects/{project_id}/guest-review-packs    -> build the PDF for one guest, store it,
                                                       return a signed link (expires_in 3600)
  POST /projects/{project_id}/guest-confirmations   -> record confirmed / changes_requested /
                                                       rejected and apply the state machine
  GET  /projects/{project_id}/guest-review-state    -> read-only ledger (QA and driver)

Nothing in this module (or anywhere in app/) opens a mail, SMS or IM channel and nothing calls
an outbound HTTP client: a pack leaves the system only when a person downloads it through the
signed link. tests/test_no_outbound_channel.py enforces that mechanically.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Identity, get_identity, get_session, get_storage
from app.api.routes_storage import serve_signed_link
from app.models.ip import IpOutput
from app.schemas.guest import (
    ConfirmationRequest,
    ConfirmationResponse,
    PackRequest,
    PackResponse,
    ProjectStateOutput,
    ProjectStateResponse,
)
from app.services import review_pack

router = APIRouter(tags=["guest-review"])


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, review_pack.NotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, review_pack.Conflict):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=422, detail=str(exc))


@router.post("/projects/{project_id}/guest-review-packs", response_model=PackResponse, status_code=201)
def create_guest_review_pack(
    project_id: uuid.UUID,
    payload: PackRequest,
    db: Session = Depends(get_session),
    identity: Identity = Depends(get_identity),
    storage=Depends(get_storage),
) -> PackResponse:
    try:
        pack, url = review_pack.generate_pack(
            db,
            org_id=identity.org_id,
            site_id=identity.site_id,
            created_by=identity.created_by,
            project_id=project_id,
            guest_id=payload.guest_id,
            storage=storage,
        )
    except (review_pack.NotFound, review_pack.Conflict, review_pack.ValidationError) as exc:
        raise _http(exc) from exc
    return PackResponse(
        pack_id=pack.id,
        project_id=pack.project_id,
        guest_id=pack.guest_id,
        page_count=pack.page_count,
        size_bytes=pack.size_bytes,
        sha256=pack.sha256,
        output_ids=pack.output_ids,
        storage_key=pack.storage_key,
        generated_at=pack.generated_at,
        download_url=url,
        expires_in=review_pack.SIGNED_URL_TTL_SECONDS,
        expires_at=pack.expires_at,
    )


@router.post(
    "/projects/{project_id}/guest-confirmations",
    response_model=ConfirmationResponse,
    status_code=201,
)
def create_guest_confirmation(
    project_id: uuid.UUID,
    payload: ConfirmationRequest,
    db: Session = Depends(get_session),
    identity: Identity = Depends(get_identity),
) -> ConfirmationResponse:
    try:
        outcome = review_pack.register_result(
            db,
            org_id=identity.org_id,
            site_id=identity.site_id,
            created_by=identity.created_by,
            project_id=project_id,
            guest_id=payload.guest_id,
            guest_display_name=payload.guest_display_name,
            result=payload.result,
            confirmed_items=payload.confirmed_items,
            evidence_key=payload.evidence_key,
            note=payload.note,
        )
    except (review_pack.NotFound, review_pack.Conflict, review_pack.ValidationError) as exc:
        raise _http(exc) from exc
    return ConfirmationResponse(
        confirmation_id=uuid.UUID(outcome["confirmation_id"]),
        guest_id=payload.guest_id,
        guest_display_name=payload.guest_display_name,
        result=payload.result,
        confirmed_items=sorted(set(payload.confirmed_items)),
        reverted_output_ids=outcome["reverted_output_ids"],
        project_guests=outcome["project_guests"],
        confirmed_guests=outcome["confirmed_guests"],
        all_guests_confirmed=outcome["all_guests_confirmed"],
        guest_confirmed_output_ids=outcome["guest_confirmed_output_ids"],
    )


@router.get("/guest-review-packs/download")
def download_guest_review_pack(request: Request, storage=Depends(get_storage)) -> Response:
    """Public download route for links returned by the pack endpoint (signed, 1 hour)."""
    return serve_signed_link(storage, request.url.query)


@router.get("/projects/{project_id}/guest-review-state", response_model=ProjectStateResponse)
def guest_review_state(
    project_id: uuid.UUID,
    db: Session = Depends(get_session),
    identity: Identity = Depends(get_identity),
) -> ProjectStateResponse:
    try:
        review_pack.load_project(db, identity.org_id, project_id)
    except review_pack.NotFound as exc:
        raise _http(exc) from exc
    guests = review_pack.active_guests(db, identity.org_id, project_id)
    latest = review_pack.latest_results(db, identity.org_id, project_id, [g.id for g in guests])
    outs = db.scalars(
        select(IpOutput)
        .where(
            IpOutput.project_id == project_id,
            IpOutput.org_id == identity.org_id,
            IpOutput.deleted_at.is_(None),
        )
        .order_by(IpOutput.guest_code, IpOutput.kind, IpOutput.title)
    ).all()
    all_confirmed = bool(guests) and all(latest.get(g.id) == "confirmed" for g in guests)
    return ProjectStateResponse(
        project_id=project_id,
        guests=[
            {
                "guest_id": str(g.id),
                "guest_code": g.guest_code,
                "guest_display_name": g.guest_display_name,
                "latest_result": latest.get(g.id),
            }
            for g in guests
        ],
        outputs=[
            ProjectStateOutput(
                output_id=o.id,
                guest_code=o.guest_code,
                kind=o.kind,
                title=o.title,
                review_status=o.review_status,
                guest_confirmed=o.guest_confirmed,
                version=o.version,
            )
            for o in outs
        ],
        all_guests_confirmed=all_confirmed,
    )