import io
import json
import os
from datetime import datetime, timedelta

from srht.config import _cfg
from srht.objects import (
    Job,
    StorageInventory,
    StorageInventoryScan,
    StorageInventoryStaging,
    Tag,
    TaskSchedule,
    Upload,
    UploadDigest,
    UploadHashConflict,
    User,
)
from srht.tasks import (
    BackfillMissingUploadDigests,
    BatchGenerateImageCaptions,
    BatchGenerateImageTags,
    CheckUploadIntegrity,
    GenerateImageThumbnail,
    RunStorageInventory,
    Task,
    TaskType,
)
import srht.tasks.image_caption_tags as image_caption_tags
import srht.tasks.image_thumbnail as image_thumbnail
from srht.tasks.basetask import TaskStatus
from srht.database import db
import manage
from srht.upload_integrity import INTEGRITY_ERROR, INTEGRITY_OK
from srht.storage_inventory import count_storage_inventory_orphans


def test_upload_file(client, test_user):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"this is a test file"), "test.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    result = json.loads(response.data)
    assert result["success"] is True
    assert "url" in result
    assert "hash" in result

    # Verify file is viewable
    url = result["url"]
    path = url.split("/")[-1]

    response = client.get(f"/f/{path}")
    assert response.status_code == 200
    assert response.data == b"this is a test file"


def test_duplicate_upload_does_not_record_upload_conflict(client, test_user, app):
    payload = b"same content uploaded twice"

    first = client.post(
        "/api/upload",
        data={"key": test_user.apiKey, "file": (io.BytesIO(payload), "first.txt")},
        content_type="multipart/form-data",
    )
    assert first.status_code == 200

    second = client.post(
        "/api/upload",
        data={"key": test_user.apiKey, "file": (io.BytesIO(payload), "second.txt")},
        content_type="multipart/form-data",
    )
    assert second.status_code == 200

    first_body = json.loads(first.data)
    second_body = json.loads(second.data)
    assert first_body["hash"] == second_body["hash"]
    assert first_body["url"] == second_body["url"]

    with app.app_context():
        upload_conflicts = UploadHashConflict.query.filter(
            UploadHashConflict.context == "upload"
        ).count()
        assert upload_conflicts == 0


def test_delete_file(client, test_user):
    # First upload
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"file to delete"), "delete_me.txt")}
    upload_response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    result = json.loads(upload_response.data)
    filename = result["url"].split("/")[-1]

    # Then delete
    delete_data = {"key": test_user.apiKey, "filename": filename}
    delete_response = client.post("/api/delete", data=delete_data)
    assert delete_response.status_code == 200
    assert json.loads(delete_response.data)["success"] is True

    # Verify it's gone
    get_response = client.get(f"/f/{filename}")
    assert get_response.status_code == 404


def test_upload_invalid_key(client):
    data = {"key": "invalid_key", "file": (io.BytesIO(b"test"), "test.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 403
    assert b"API key not recognized" in response.data


def test_thumbnail_task_queued(client, test_user, app):
    # Use 1.png from _static
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "1.png")}

    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200
    assert json.loads(response.data)["success"] is True

    # Check if a thumbnail task was queued in the database
    with app.app_context():
        # Verify Job exists
        job = Job.query.filter(Job.tasktype == TaskType.THUMBNAIL).first()
        assert job is not None

        # Verify job was queued
        assert job.status == int(TaskStatus.QUEUED)


def test_thumbnail_execution(client, test_user, app, monkeypatch):
    monkeypatch.setattr(image_caption_tags, "_HAS_ML_DEPS", False)
    # 1. Upload an image
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "test_image.png")}

    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    # 2. Claim and run the queued task
    with app.app_context():
        task = None
        for _ in range(3):
            candidate = Task.get_next_task()
            assert candidate is not None
            if isinstance(candidate, GenerateImageThumbnail):
                task = candidate
                break
            candidate.run()

        assert task is not None

        claimed_job = Job.query.filter(Job.id == task.jobid).first()
        assert claimed_job is not None
        assert claimed_job.status == int(TaskStatus.CLAIMED)
        assert claimed_job.processid is not None
        assert claimed_job.timeclaimed is not None

        task.run()

        # 3. Verify results in DB
        upload = Upload.query.filter(Upload.id == task.uploadid).first()
        assert upload.thumbnail is not None
        assert upload.thumbnail.startswith("thumbnails/")

        # 4. Verify file exists on disk
        storage_path = os.environ.get("storage")
        thumb_full_path = os.path.join(storage_path, upload.thumbnail)
        assert os.path.exists(thumb_full_path)

        # 5. Verify it's viewable via HTML route
        response = client.get(f"/f/{upload.thumbnail}")
        assert response.status_code == 200
        assert response.mimetype.startswith("image/")


def test_video_thumbnail_execution(client, test_user, app, monkeypatch):
    monkeypatch.setattr(image_caption_tags, "_HAS_ML_DEPS", False)
    # 1. Upload a video
    video_filename = "500_Tage_20_Prozent_geimpft.webm.480p.vp9.webm"
    with open(f"tests/test_files/{video_filename}", "rb") as f:
        video_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(video_data), video_filename)}

    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    # 2. Claim and run the queued task
    with app.app_context():
        task = None
        for _ in range(3):
            candidate = Task.get_next_task()
            assert candidate is not None
            if isinstance(candidate, GenerateImageThumbnail):
                task = candidate
                break
            candidate.run()

        assert task is not None

        claimed_job = Job.query.filter(Job.id == task.jobid).first()
        assert claimed_job is not None
        assert claimed_job.status == int(TaskStatus.CLAIMED)
        assert claimed_job.processid is not None
        assert claimed_job.timeclaimed is not None

        task.run()

        # 3. Verify results in DB
        upload = Upload.query.filter(Upload.id == task.uploadid).first()
        assert upload.thumbnail is not None
        assert upload.thumbnail.endswith(".png")

        # 4. Verify file exists on disk
        storage_path = os.environ.get("storage")
        thumb_full_path = os.path.join(storage_path, upload.thumbnail)
        assert os.path.exists(thumb_full_path)

        # 5. Verify it's viewable via HTML route
        response = client.get(f"/f/{upload.thumbnail}")
        assert response.status_code == 200
        assert response.mimetype == "image/png"


def _claim_tasks(app, max_count=4):
    claimed = []
    with app.app_context():
        for _ in range(max_count):
            task = Task.get_next_task()
            if not task:
                break
            claimed.append(task)
    return claimed


def _set_ai_opt_in_for_user(app, user_id: int, enabled: bool):
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user is not None
        user.ai_opt_in = enabled
        db.session.commit()


def test_caption_task_queued(client, test_user, app, monkeypatch):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "1.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200
    assert json.loads(response.data)["success"] is True

    _set_ai_opt_in_for_user(app, test_user.id, True)

    with app.app_context():
        # Thumbnail should be queued immediately after upload
        thumbnail_job = Job.query.filter(Job.tasktype == TaskType.THUMBNAIL).first()
        assert thumbnail_job is not None
        assert thumbnail_job.status == int(TaskStatus.QUEUED)

    # Execute thumbnail task
    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()


def test_caption_task_execution_inserts_normalized_unique_tags(client, test_user, app, monkeypatch):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "tagged.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    # First, execute the thumbnail task.
    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()

    # Queue and run caption batch.
    monkeypatch.setattr(image_caption_tags, "_HAS_ML_DEPS", True)
    monkeypatch.setattr(
        BatchGenerateImageCaptions,
        "_generate_caption",
        lambda self, path: "A red flower in a green field under sunlight.",
    )
    monkeypatch.setattr(
        BatchGenerateImageCaptions,
        "_get_moondream_model",
        lambda self: (object(), object()),
    )
    with app.app_context():
        manage.queue_caption_batch(limit=20)

    claimed = _claim_tasks(app)
    caption_task = next(
        (task for task in claimed if isinstance(task, BatchGenerateImageCaptions)), None
    )
    assert caption_task is not None

    with app.app_context():
        caption_task.run()

    # Queue and run tag batch.
    monkeypatch.setattr(
        BatchGenerateImageTags,
        "_extract_tags",
        lambda self, caption: [
            ("Red Flower", 0.91),
            ("flower", 0.52),
            ("Green Field", 0.84),
            ("green field", 0.77),
            ("sunlight", 0.64),
        ],
    )
    monkeypatch.setattr(BatchGenerateImageTags, "_get_keybert_model", lambda self: object())

    with app.app_context():
        manage.queue_tag_batch(limit=20)

    claimed = _claim_tasks(app)
    caption_task = next(
        (task for task in claimed if isinstance(task, BatchGenerateImageTags)), None
    )
    assert caption_task is not None

    with app.app_context():
        caption_task.run()
        assert caption_task.status == TaskStatus.COMPLETE

        tags = (
            db.session.query(Tag.tag, Tag.relevance)
            .filter(Tag.uploadid == thumbnail_task.uploadid)
            .order_by(Tag.tag.asc())
            .all()
        )
        values = [row[0] for row in tags]
        assert values == ["flower", "green field", "red flower", "sunlight"]
        relevances = {row[0]: row[1] for row in tags}
        assert relevances["red flower"] == 0.91
        # Keep the higher score when normalized duplicates collapse.
        assert relevances["green field"] == 0.84
        assert relevances["flower"] == 0.52
        assert relevances["sunlight"] == 0.64


def test_caption_task_skips_non_image_upload(client, test_user, app, monkeypatch):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"plain text"), "note.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    # First, execute the thumbnail task.
    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()

    # Queue a caption batch and verify unsupported media is skipped.
    monkeypatch.setattr(image_caption_tags, "_HAS_ML_DEPS", True)
    monkeypatch.setattr(
        BatchGenerateImageCaptions,
        "_generate_caption",
        lambda self, path: "this should not run",
    )
    monkeypatch.setattr(
        BatchGenerateImageCaptions,
        "_get_moondream_model",
        lambda self: (object(), object()),
    )

    with app.app_context():
        manage.queue_caption_batch(limit=20)

    claimed = _claim_tasks(app)
    caption_task = next(
        (task for task in claimed if isinstance(task, BatchGenerateImageCaptions)), None
    )
    assert caption_task is not None

    with app.app_context():
        caption_task.run()
        upload_id = caption_task.upload_ids[0]
        upload = Upload.query.filter(Upload.id == upload_id).one()
        assert upload.caption is None
        assert upload.caption_complete is True
        tags = db.session.query(Tag).filter(Tag.uploadid == upload_id).all()
        assert tags == []


def test_caption_task_does_not_requeue_unsupported_upload(client, test_user, app, monkeypatch):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"plain text"), "note.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()

    monkeypatch.setattr(image_caption_tags, "_HAS_ML_DEPS", True)
    monkeypatch.setattr(
        BatchGenerateImageCaptions,
        "_generate_caption",
        lambda self, path: "this should not run",
    )
    monkeypatch.setattr(
        BatchGenerateImageCaptions,
        "_get_moondream_model",
        lambda self: (object(), object()),
    )

    with app.app_context():
        manage.queue_caption_batch(limit=20)

    claimed = _claim_tasks(app)
    caption_task = next(
        (task for task in claimed if isinstance(task, BatchGenerateImageCaptions)), None
    )
    assert caption_task is not None

    with app.app_context():
        caption_task.run()
        upload_id = caption_task.upload_ids[0]
        upload = Upload.query.filter(Upload.id == upload_id).one()
        assert upload.caption is None
        assert upload.caption_complete is True

        jobs_before = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).count()
        manage.queue_caption_batch(limit=20)
        jobs_after = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).count()
        assert jobs_after == jobs_before


def test_queue_tag_batch_skips_whitespace_only_caption(client, test_user, app):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "whitespace-caption.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()
        upload = Upload.query.filter(Upload.id == thumbnail_task.uploadid).one()
        upload.caption = "   "
        upload.caption_complete = True
        db.session.add(upload)
        db.session.commit()

        manage.queue_tag_batch(limit=20)
        batch_job = Job.query.filter(Job.tasktype == TaskType.BATCH_TAGS).first()
        assert batch_job is None


def test_queue_caption_batch_requires_thumbnail(client, test_user, app):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "needs-thumb.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    with app.app_context():
        manage.queue_caption_batch(limit=20)
        batch_job = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).first()
        assert batch_job is None

    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()
        manage.queue_caption_batch(limit=20)
        batch_job = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).first()
        assert batch_job is not None
        assert batch_job.status == int(TaskStatus.QUEUED)


def test_queue_caption_batch_skips_if_active(client, test_user, app):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "active-batch.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()
        manage.queue_caption_batch(limit=20)
        manage.queue_caption_batch(limit=20)

        batch_jobs = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).all()
        assert len(batch_jobs) == 1


def test_task_run_queues_due_schedules_before_fetching_jobs(client, test_user, app, monkeypatch):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "scheduled.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    _set_ai_opt_in_for_user(app, test_user.id, True)

    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()
        TaskSchedule.ensure_defaults()
        schedule = TaskSchedule.query.filter(
            TaskSchedule.tasktype == int(TaskType.BATCH_CAPTIONS)
        ).first()
        assert schedule is not None
        due_time = datetime.now() - timedelta(minutes=1)
        schedule.next_run_time = due_time
        db.session.commit()

    monkeypatch.setattr(Task, "get_next_task", lambda: None)

    with app.app_context():
        manage.do_task(1)

        queued_job = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).first()
        assert queued_job is not None
        assert queued_job.status == int(TaskStatus.QUEUED)

        updated_schedule = (
            db.session.query(TaskSchedule)
            .filter(TaskSchedule.tasktype == int(TaskType.BATCH_CAPTIONS))
            .first()
        )
        assert updated_schedule is not None
        assert updated_schedule.next_run_time > due_time


def test_storage_inventory_scan_stages_and_reports_orphans(client, test_user, app):
    storage_root = os.environ["storage"]
    os.makedirs(os.path.join(storage_root, "thumbnails"), exist_ok=True)

    with open(os.path.join(storage_root, "known.txt"), "wb") as file_obj:
        file_obj.write(b"known")
    with open(os.path.join(storage_root, "orphan.txt"), "wb") as file_obj:
        file_obj.write(b"orphan")
    with open(os.path.join(storage_root, "thumbnails", "excluded.txt"), "wb") as file_obj:
        file_obj.write(b"thumbnail")

    with app.app_context():
        upload = Upload()
        upload.user_id = test_user.id
        upload.hash = "known-hash"
        upload.url_key = "known-hash"
        upload.path = "known.txt"
        upload.thumbnail = "thumbnails/excluded.txt"
        db.session.add(upload)
        db.session.commit()

        queued = manage.queue_storage_inventory(batch_size=100)
        assert queued is not None

    claimed = _claim_tasks(app)
    inventory_task = next((task for task in claimed if isinstance(task, RunStorageInventory)), None)
    assert inventory_task is not None

    with app.app_context():
        inventory_task.run()

        live_paths = {row.path for row in StorageInventory.query.all()}
        assert live_paths == {"known.txt", "orphan.txt", "thumbnails/excluded.txt"}

        staging_paths = {row.path for row in StorageInventoryStaging.query.all()}
        assert staging_paths == live_paths

        thumbnail_rows = StorageInventory.query.filter(StorageInventory.thumbnail.is_(True)).all()
        assert {row.path for row in thumbnail_rows} == {"thumbnails/excluded.txt"}

        scan = StorageInventoryScan.query.order_by(StorageInventoryScan.id.desc()).first()
        assert scan is not None
        assert scan.status == "complete"

        orphan_count = count_storage_inventory_orphans()
        assert orphan_count == 1


def test_upload_does_not_inline_queue_digest_backfill(client, test_user, app):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"digest path"), "digest-path.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    with app.app_context():
        backfill_jobs = Job.query.filter(
            Job.tasktype == int(TaskType.BACKFILL_UPLOAD_DIGESTS)
        ).count()
        assert backfill_jobs == 0


def test_digest_backfill_task_fills_missing_latest_digest(client, test_user, app):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"needs digest backfill"), "needs.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    with app.app_context():
        upload = Upload.query.order_by(Upload.id.desc()).first()
        assert upload is not None
        upload_id = upload.id

        existing_digest = UploadDigest.query.filter(UploadDigest.upload_id == upload_id).first()
        assert existing_digest is not None

        db.session.delete(existing_digest)
        db.session.commit()

        missing_digest = UploadDigest.query.filter(UploadDigest.upload_id == upload_id).first()
        assert missing_digest is None

        queued = manage.queue_digest_backfill_batch(batch_size=50)
        assert queued is not None

    claimed = _claim_tasks(app)
    digest_task = next(
        (task for task in claimed if isinstance(task, BackfillMissingUploadDigests)), None
    )
    assert digest_task is not None

    with app.app_context():
        digest_task.run()
        restored_digest = UploadDigest.query.filter(UploadDigest.upload_id == upload_id).first()
        assert restored_digest is not None
        assert restored_digest.digest


def test_digest_backfill_queue_ignores_broken_integrity_uploads(client, test_user, app):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"broken state"), "broken.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    with app.app_context():
        upload = Upload.query.order_by(Upload.id.desc()).first()
        assert upload is not None

        digest = UploadDigest.query.filter(UploadDigest.upload_id == upload.id).first()
        assert digest is not None
        db.session.delete(digest)

        upload.integrity_state = "missing"
        db.session.add(upload)
        db.session.commit()

        queued = manage.queue_digest_backfill_batch(batch_size=50)
        assert queued is None


def test_upload_integrity_task_detects_missing_digest_record(client, test_user, app):
    data = {"key": test_user.apiKey, "file": (io.BytesIO(b"integrity check"), "integrity.txt")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    with app.app_context():
        upload = Upload.query.order_by(Upload.id.desc()).first()
        assert upload is not None
        upload_id = upload.id

        digest = UploadDigest.query.filter(UploadDigest.upload_id == upload_id).first()
        assert digest is not None
        db.session.delete(digest)

        upload.validate_next = datetime.now() - timedelta(minutes=5)
        upload.integrity_state = INTEGRITY_OK
        upload.integrity_detail = None
        db.session.add(upload)
        db.session.commit()

        queued = manage.queue_upload_integrity_batch(batch_size=50)
        assert queued is not None

    claimed = _claim_tasks(app)
    integrity_task = next(
        (task for task in claimed if isinstance(task, CheckUploadIntegrity)), None
    )
    assert integrity_task is not None

    with app.app_context():
        integrity_task.run()
        refreshed = db.session.get(Upload, upload_id)
        assert refreshed is not None
        assert refreshed.integrity_state == INTEGRITY_ERROR
        assert refreshed.integrity_detail == "Missing latest digest record"
        assert refreshed.validated_at is not None
        assert refreshed.validate_next is not None


def test_task_get_next_task_skips_old_version_jobs(app):
    with app.app_context():
        old_job = Job(
            status=int(TaskStatus.QUEUED),
            tasktype=int(TaskType.THUMBNAIL),
            priority=10,
            version=Task.LATEST_VERSION - 1,
            pickledclass=b"",
            taskmetadata={"uploadid": 1, "example": "old"},
        )
        old_job.created = datetime.now() - timedelta(minutes=10)

        new_job = Job(
            status=int(TaskStatus.QUEUED),
            tasktype=int(TaskType.THUMBNAIL),
            priority=10,
            version=Task.LATEST_VERSION,
            pickledclass=b"",
            taskmetadata={"uploadid": 1, "example": "new"},
        )
        new_job.created = datetime.now() - timedelta(minutes=5)

        db.session.add_all([old_job, new_job])
        db.session.commit()

        task = Task.get_next_task()
        assert task is not None
        assert task.jobid == new_job.id

        stale_job = db.session.get(Job, old_job.id)
        assert stale_job is not None
        assert stale_job.status == int(TaskStatus.QUEUED)


def test_queue_caption_batch_excludes_users_without_ai_opt_in(client, test_user, app):
    with open("tests/test_files/1.png", "rb") as f:
        img_data = f.read()

    data = {"key": test_user.apiKey, "file": (io.BytesIO(img_data), "no-ai-opt-in.png")}
    response = client.post("/api/upload", data=data, content_type="multipart/form-data")
    assert response.status_code == 200

    claimed = _claim_tasks(app)
    thumbnail_task = next(
        (task for task in claimed if isinstance(task, GenerateImageThumbnail)), None
    )
    assert thumbnail_task is not None

    with app.app_context():
        thumbnail_task.run()
        manage.queue_caption_batch(limit=20)
        batch_job = Job.query.filter(Job.tasktype == TaskType.BATCH_CAPTIONS).first()
        assert batch_job is None


def test_run_due_schedules_force_bypasses_next_run_time(app):
    with app.app_context():
        TaskSchedule.ensure_defaults()
        schedule = TaskSchedule.query.filter(
            TaskSchedule.tasktype == int(TaskType.STORAGE_INVENTORY)
        ).first()
        assert schedule is not None

        schedule.next_run_time = datetime.now() + timedelta(days=30)
        db.session.commit()

        assert manage.run_due_schedules(force=False) == 0
        assert manage.run_due_schedules(force=True) >= 1

        inventory_jobs = Job.query.filter(Job.tasktype == int(TaskType.STORAGE_INVENTORY)).count()
        assert inventory_jobs == 1
