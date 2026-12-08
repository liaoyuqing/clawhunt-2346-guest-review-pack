from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import get_session
from sqlalchemy.orm import Session
from fastapi import Depends

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_session)) -> dict:
    return {"status": "ok", "db": db.execute(text("select version()")).scalar_one()[:16]}

