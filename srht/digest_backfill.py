import base64
import hashlib
import logging
from pathlib import Path

from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError

from srht.database import db
from srht.objects import Upload, UploadDigest, UploadHashConflict

LATEST_DIGEST_ALGORITHM = "blake2b-160-b64url"

logger = logging.getLogger(__name__)


def get_path_hash(path: Path) -> str:
    digest = hashlib.blake2b(digest_size=20)
    with path.open("rb") as file_obj:
        while chunk := file_obj.read(1024 * 1024):
            digest.update(chunk)
    return base64.urlsafe_b64encode(digest.digest()).decode("ascii").rstrip("=")


def ensure_upload_digest(upload_id: int, digest: str):
    existing = UploadDigest.query.filter(
        UploadDigest.upload_id == upload_id,
        UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
    ).first()
    if existing:
        return

    db.session.add(
        UploadDigest(
            upload_id=upload_id,
            algorithm=LATEST_DIGEST_ALGORITHM,
            digest=digest,
        )
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()


def record_hash_conflict(
    *,
    algorithm: str,
    digest: str,
    existing_upload_id: int,
    conflicting_upload_id: int | None,
    trigger_path: str | None,
    trigger_original_name: str | None,
    trigger_user_id: int | None,
    context: str,
):
    existing_query = UploadHashConflict.query.filter(
        UploadHashConflict.algorithm == algorithm,
        UploadHashConflict.digest == digest,
        UploadHashConflict.existing_upload_id == existing_upload_id,
        UploadHashConflict.context == context,
    )

    if conflicting_upload_id is None:
        existing_query = existing_query.filter(UploadHashConflict.conflicting_upload_id.is_(None))
    else:
        existing_query = existing_query.filter(
            UploadHashConflict.conflicting_upload_id == conflicting_upload_id
        )

    if trigger_path is None:
        existing_query = existing_query.filter(UploadHashConflict.trigger_path.is_(None))
    else:
        existing_query = existing_query.filter(UploadHashConflict.trigger_path == trigger_path)

    if existing_query.first():
        return

    db.session.add(
        UploadHashConflict(
            algorithm=algorithm,
            digest=digest,
            existing_upload_id=existing_upload_id,
            conflicting_upload_id=conflicting_upload_id,
            trigger_path=trigger_path,
            trigger_original_name=trigger_original_name,
            trigger_user_id=trigger_user_id,
            context=context,
        )
    )
    db.session.commit()


def backfill_missing_latest_digests(batch_size: int = 200) -> dict:
    missing_uploads = (
        db.session.query(Upload)
        .outerjoin(
            UploadDigest,
            and_(
                UploadDigest.upload_id == Upload.id,
                UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
            ),
        )
        .filter(UploadDigest.id.is_(None))
        # Skip uploads already flagged as broken by integrity checks.
        .filter(or_(Upload.integrity_state.is_(None), Upload.integrity_state == "ok"))
        .order_by(Upload.id.asc())
        .limit(batch_size)
        .all()
    )

    if not missing_uploads:
        return {"processed": 0, "backfilled": 0, "conflicts": 0}

    processed = 0
    backfilled = 0
    conflicts = 0

    for upload in missing_uploads:
        processed += 1
        try:
            digest = get_path_hash(upload.get_storage_path())
        except Exception as exc:
            logger.warning("Skipping digest backfill for upload %s: %s", upload.id, exc)
            continue

        db.session.add(
            UploadDigest(
                upload_id=upload.id,
                algorithm=LATEST_DIGEST_ALGORITHM,
                digest=digest,
            )
        )
        try:
            db.session.commit()
            backfilled += 1
        except IntegrityError:
            db.session.rollback()
            existing_digest = UploadDigest.query.filter(
                UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
                UploadDigest.digest == digest,
            ).first()
            if existing_digest and existing_digest.upload_id != upload.id:
                record_hash_conflict(
                    algorithm=LATEST_DIGEST_ALGORITHM,
                    digest=digest,
                    existing_upload_id=existing_digest.upload_id,
                    conflicting_upload_id=upload.id,
                    trigger_path=upload.path,
                    trigger_original_name=upload.original_name,
                    trigger_user_id=upload.user_id,
                    context="backfill",
                )
                conflicts += 1

    return {"processed": processed, "backfilled": backfilled, "conflicts": conflicts}


def count_missing_latest_digests() -> int:
    return (
        db.session.query(Upload)
        .outerjoin(
            UploadDigest,
            and_(
                UploadDigest.upload_id == Upload.id,
                UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
            ),
        )
        .filter(UploadDigest.id.is_(None))
        .filter(or_(Upload.integrity_state.is_(None), Upload.integrity_state == "ok"))
        .count()
    )


def backfill_all_missing_latest_digests(batch_size: int = 2000) -> dict:
    totals = {"processed": 0, "backfilled": 0, "conflicts": 0}

    while True:
        batch = backfill_missing_latest_digests(batch_size=batch_size)
        totals["processed"] += batch["processed"]
        totals["backfilled"] += batch["backfilled"]
        totals["conflicts"] += batch["conflicts"]
        if batch["processed"] == 0:
            break

    totals["remaining"] = count_missing_latest_digests()
    return totals
