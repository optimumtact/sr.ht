import os
from datetime import datetime

from sqlalchemy import text

from srht.config import _cfg
from srht.database import db
from srht.objects import (
    StorageInventory,
    StorageInventoryScan,
    StorageInventoryStaging,
    Upload,
)


def run_storage_inventory(batch_size: int = 2000) -> dict:
    storage_root = _cfg("storage")
    if not storage_root:
        raise RuntimeError("Storage directory is not configured")

    storage_path = os.path.abspath(storage_root)
    scanned_at = datetime.now()

    scan = StorageInventoryScan(
        status="running",
        started_at=scanned_at,
        files_seen=0,
        staging_count=0,
    )
    db.session.add(scan)
    db.session.commit()

    try:
        db.session.query(StorageInventoryStaging).delete(synchronize_session=False)
        db.session.commit()

        files_seen = 0
        staging_count = 0
        pending = []

        with os.scandir(storage_path) as entries:
            for entry in entries:
                files_seen += 1

                if entry.name == "thumbnails":
                    continue

                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue

                    stat_result = entry.stat(follow_symlinks=False)
                    relative_path = os.path.relpath(entry.path, storage_path)
                    pending.append(
                        {
                            "path": relative_path,
                            "size_bytes": stat_result.st_size,
                            "modified_at": datetime.fromtimestamp(stat_result.st_mtime),
                            "scanned_at": scanned_at,
                        }
                    )
                except FileNotFoundError:
                    continue

                if len(pending) >= batch_size:
                    db.session.bulk_insert_mappings(StorageInventoryStaging, pending)
                    db.session.commit()
                    staging_count += len(pending)
                    pending = []

        if pending:
            db.session.bulk_insert_mappings(StorageInventoryStaging, pending)
            db.session.commit()
            staging_count += len(pending)

        scan.files_seen = files_seen
        scan.staging_count = staging_count
        db.session.add(scan)
        db.session.commit()

        bind = db.session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            db.session.execute(text("TRUNCATE TABLE storage_inventory"))
        else:
            db.session.execute(text("DELETE FROM storage_inventory"))

        db.session.execute(text("""
                INSERT INTO storage_inventory (path, size_bytes, modified_at, scanned_at)
                SELECT path, size_bytes, modified_at, scanned_at
                FROM storage_inventory_staging
                """))
        db.session.commit()

        scan.status = "complete"
        scan.completed_at = datetime.now()
        scan.error_detail = None
        db.session.add(scan)
        db.session.commit()

        return {
            "files_seen": files_seen,
            "staging_count": staging_count,
        }
    except Exception as exc:
        db.session.rollback()
        scan.status = "failed"
        scan.completed_at = datetime.now()
        scan.error_detail = str(exc)
        db.session.add(scan)
        db.session.commit()
        raise


def count_storage_inventory_orphans() -> int:
    return (
        db.session.query(StorageInventory)
        .outerjoin(Upload, Upload.path == StorageInventory.path)
        .filter(Upload.id.is_(None))
        .count()
    )
