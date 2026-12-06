import logging
import random
from datetime import datetime, timedelta

from sqlalchemy import and_, case, or_

from srht.database import db
from srht.digest_backfill import LATEST_DIGEST_ALGORITHM, get_path_hash
from srht.objects import Upload, UploadDigest

logger = logging.getLogger(__name__)

INTEGRITY_OK = "ok"
INTEGRITY_MISSING = "missing"
INTEGRITY_MISMATCH = "mismatch"
INTEGRITY_ERROR = "error"

VALID_INTEGRITY_STATES = {
    INTEGRITY_OK,
    INTEGRITY_MISSING,
    INTEGRITY_MISMATCH,
    INTEGRITY_ERROR,
}


def _next_validation_time(base_time: datetime | None = None) -> datetime:
    now = base_time or datetime.now()
    # Full randomization across the entire 0..6 month window.
    max_seconds = 180 * 24 * 60 * 60
    seconds_offset = random.randint(0, max_seconds)
    return now + timedelta(seconds=seconds_offset)


def _due_integrity_uploads_query(now: datetime):
    return (
        db.session.query(Upload)
        .filter(or_(Upload.validate_next.is_(None), Upload.validate_next <= now))
        .order_by(
            case((Upload.validate_next.is_(None), 0), else_=1),
            Upload.validate_next.asc(),
            Upload.id.asc(),
        )
    )


def count_due_upload_integrity_checks(now: datetime | None = None) -> int:
    return _due_integrity_uploads_query(now or datetime.now()).count()


def run_upload_integrity_checks_batch(batch_size: int = 200) -> dict:
    now = datetime.now()
    due_uploads = _due_integrity_uploads_query(now).limit(batch_size).all()
    if not due_uploads:
        return {
            "processed": 0,
            "ok": 0,
            "missing": 0,
            "mismatch": 0,
            "error": 0,
            "skipped": 0,
            "remaining": 0,
        }

    stats = {
        "processed": 0,
        "ok": 0,
        "missing": 0,
        "mismatch": 0,
        "error": 0,
        "skipped": 0,
    }

    for upload in due_uploads:
        stats["processed"] += 1

        state = INTEGRITY_OK
        detail = None
        checked_at = datetime.now()
        validate_next = _next_validation_time(checked_at)

        try:
            storage_path = upload.get_storage_path()
            if not storage_path.exists():
                state = INTEGRITY_MISSING
                detail = "Upload file is missing from storage"
            else:
                expected_digest = UploadDigest.query.filter(
                    and_(
                        UploadDigest.upload_id == upload.id,
                        UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
                    )
                ).first()
                if expected_digest is None:
                    state = INTEGRITY_ERROR
                    detail = "Missing latest digest record"
                else:
                    actual_digest = get_path_hash(storage_path)
                    if actual_digest != expected_digest.digest:
                        state = INTEGRITY_MISMATCH
                        detail = f"Digest mismatch expected={expected_digest.digest} actual={actual_digest}"
        except Exception as exc:
            state = INTEGRITY_ERROR
            detail = str(exc)

        upload.integrity_state = state
        upload.integrity_detail = detail
        upload.validated_at = checked_at
        upload.validate_next = validate_next
        db.session.add(upload)

        try:
            db.session.commit()
            stats[state] += 1
        except Exception as exc:
            db.session.rollback()
            stats["skipped"] += 1
            logger.warning("Failed to persist integrity update for upload %s: %s", upload.id, exc)

    stats["remaining"] = count_due_upload_integrity_checks()
    return stats
