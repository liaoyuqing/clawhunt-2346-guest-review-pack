"""Download endpoints for signed links.

  /api/storage/download                - link as issued by the storage stub
  /api/ip/guest-review-packs/download  - public link returned by the pack endpoint

Both refuse expired links with 410 and tampered links with 403, which is what makes the 1 hour
validity testable without a real object store.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response

from app.api.deps import get_storage
from app.storage.base import ObjectNotFound, SignatureExpired, SignatureInvalid

router = APIRouter(tags=["storage"])


def serve_signed_link(storage, query: str) -> Response:
    """Open a signed query string; 403 tampered, 410 expired, 404 missing."""
    try:
        key, data = storage.open(query)
    except SignatureExpired as exc:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(exc)) from exc
    except SignatureInvalid as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (ObjectNotFound, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{key.rsplit("/", 1)[-1]}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/storage/download")
def download(request: Request, storage=Depends(get_storage)) -> Response:
    return serve_signed_link(storage, request.url.query)