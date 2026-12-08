"""Admin CLI: seed / reset the fictional demo project and rebuild its sample review pack.

Usage (DATABASE_URL must be set in the environment):
  python -m app.cli seed          # insert the demo rows (idempotent)
  python -m app.cli seed --reset  # wipe the demo rows and insert them again
  python -m app.cli build-pack --out samples/guest-review-pack-sample.pdf
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import delete

from app.core.config import Settings
from app.db import build_engine, build_session_factory, session_scope
from app.demo_data import (
    CREATOR_ID,
    GUESTS,
    GUEST_A,
    ORG_ID,
    OUTPUTS,
    PROJECT_ID,
    PROJECT_TITLE,
    SAMPLE_GENERATED_AT,
    SITE_ID,
)
from app.models.ip import GuestConfirmation, GuestReviewPack, IpGuest, IpOutput, IpProject
from app.services import review_pack
from app.storage import LocalObjectStorage


def seed(session, *, reset: bool = False) -> dict:
    """Upsert project, guests and outputs by their fixed demo UUIDs.

    reset=True first deletes every row of the demo organisation, so a test that mutated
    review_status cannot leak into the next one.
    """
    if reset:
        for model in (GuestConfirmation, GuestReviewPack, IpOutput, IpGuest, IpProject):
            session.execute(delete(model).where(model.org_id == ORG_ID))
        session.flush()
    if session.get(IpProject, PROJECT_ID) is None:
        session.add(
            IpProject(
                id=PROJECT_ID,
                org_id=ORG_ID,
                site_id=SITE_ID,
                created_by=CREATOR_ID,
                title=PROJECT_TITLE,
            )
        )
    for g in GUESTS:
        if session.get(IpGuest, g["id"]) is None:
            session.add(
                IpGuest(
                    id=g["id"],
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    created_by=CREATOR_ID,
                    project_id=PROJECT_ID,
                    guest_code=g["code"],
                    guest_display_name=g["display_name"],
                    sort_order=g["sort_order"],
                )
            )
    for row in OUTPUTS:
        if session.get(IpOutput, row["id"]) is None:
            session.add(IpOutput(**row))
    session.flush()
    return {"project_id": str(PROJECT_ID), "guests": len(GUESTS), "outputs": len(OUTPUTS)}


def build_pack(session, settings: Settings, out_path: Path) -> dict:
    """Regenerate the sample pack for guest A at the fixed demo timestamp and write it out."""
    storage = LocalObjectStorage(settings.storage_local_root).for_org(ORG_ID)
    stamp = int(SAMPLE_GENERATED_AT.timestamp())
    pack, _ = review_pack.generate_pack(
        session,
        org_id=ORG_ID,
        site_id=SITE_ID,
        created_by=CREATOR_ID,
        project_id=PROJECT_ID,
        guest_id=GUEST_A["id"],
        storage=storage,
        now=SAMPLE_GENERATED_AT,
    )
    # read the object back through a link signed at the same instant, then write the sample out
    link = storage.sign(pack.storage_key, review_pack.SIGNED_URL_TTL_SECONDS, now=stamp)
    _, data = storage.open(link.url.split("?", 1)[1], now=stamp)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    return {
        "path": out_path.as_posix(),
        "page_count": pack.page_count,
        "size_bytes": pack.size_bytes,
        "sha256": pack.sha256,
        "output_ids": pack.output_ids,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sd = sub.add_parser("seed", help="insert the fictional demo project/guests/outputs")
    sd.add_argument("--reset", action="store_true", help="delete the demo organisation first")
    bp = sub.add_parser("build-pack", help="regenerate the sample guest review pack PDF")
    bp.add_argument("--out", default="samples/guest-review-pack-sample.pdf")
    bp.add_argument("--reset", action="store_true", help="delete the demo organisation first")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    factory = build_session_factory(build_engine(settings))
    with session_scope(factory) as session:
        if args.cmd == "seed":
            print(seed(session, reset=args.reset))
        else:
            seed(session, reset=args.reset)
            print(build_pack(session, settings, Path(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
