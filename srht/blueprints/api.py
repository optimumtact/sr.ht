import base64
import hashlib
import os
from pathlib import Path

from flask import Blueprint, request
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from srht.common import file_link, json_output
from srht.config import _cfg
from srht.database import db
from srht.digest_backfill import LATEST_DIGEST_ALGORITHM, ensure_upload_digest
from srht.objects import Upload, UploadDigest, User
from srht.tasks import GenerateImageThumbnail

api = Blueprint("api", __name__, template_folder="../../templates")


@api.route("/api/resetkey", methods=["POST"])
@json_output
def reset_key():
    key = request.form.get("key")
    if not key:
        return {"error": "Maybe you should include the actual key, dumbass"}, 400
    user = User.query.filter(User.apiKey == key).first()
    if not user:
        return {"error": "API key not recognized"}, 403
    user.generate_api_key()
    db.session.commit()
    return {"key": user.apiKey}


@api.route("/api/upload", methods=["POST"])
@json_output
def upload():
    key = request.form.get("key")
    f = request.files.get("file")
    if not key:
        return {"error": "API key is required"}, 401
    if not f:
        return {"error": "File is required"}, 400
    user = User.query.filter(User.apiKey == key).first()
    if not user:
        return {"error": "API key not recognized"}, 403
    filename = "".join(c for c in f.filename if c.isalnum() or c == ".")

    content_hash = get_content_hash(f)

    existing_digest = UploadDigest.query.filter(
        UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
        UploadDigest.digest == content_hash,
    ).first()
    if existing_digest:
        existing_upload = db.session.get(Upload, existing_digest.upload_id)
        if existing_upload:
            return {
                "success": True,
                "hash": existing_upload.effective_url_key(),
                "shorthash": existing_upload.shorthash,
                "url": file_link(existing_upload.path),
            }

    existing = Upload.query.filter(
        or_(Upload.url_key == content_hash, Upload.hash == content_hash)
    ).first()
    if existing:
        if not existing.url_key:
            existing.url_key = existing.hash
            db.session.add(existing)
            db.session.commit()
        ensure_upload_digest(existing.id, content_hash)
        return {
            "success": True,
            "hash": existing.effective_url_key(),
            "shorthash": existing.shorthash,
            "url": file_link(existing.path),
        }

    upload = Upload()
    upload.user = user
    upload.hash = content_hash
    upload.url_key = content_hash
    upload.path = os.path.join(upload.url_key + extension(filename))
    upload.original_name = filename

    # Save files to the directories as required
    upload.save_file(f)

    if upload.effective_url_key() is None:
        return {"success": False, "error": "Upload interrupted"}

    db.session.add(upload)
    db.session.flush()
    db.session.add(
        UploadDigest(
            upload_id=upload.id,
            algorithm=LATEST_DIGEST_ALGORITHM,
            digest=content_hash,
        )
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing_digest = UploadDigest.query.filter(
            UploadDigest.algorithm == LATEST_DIGEST_ALGORITHM,
            UploadDigest.digest == content_hash,
        ).first()
        if existing_digest:
            existing_upload = db.session.get(Upload, existing_digest.upload_id)
            if existing_upload:
                storage_path = upload.get_storage_path()
                if storage_path.exists():
                    storage_path.unlink()
                return {
                    "success": True,
                    "hash": existing_upload.effective_url_key(),
                    "shorthash": existing_upload.shorthash,
                    "url": file_link(existing_upload.path),
                }
        raise

    task = GenerateImageThumbnail(upload.id)
    task.queue()
    return {
        "success": True,
        "hash": upload.effective_url_key(),
        "url": file_link(upload.path),
    }


@api.route("/api/delete", methods=["POST"])
@json_output
def delete():
    key = request.form.get("key")
    filename = request.form.get("filename")
    if not key:
        return {"error": "API key is required"}, 401
    if not filename:
        return {"error": "File is required"}, 400
    user = User.query.filter(User.apiKey == key).first()
    if not user:
        return {"error": "API key not recognized"}, 403
    file = Upload.query.filter_by(path=filename).first()
    if file and (user.admin or user == file.user):
        db.session.delete(file)
        full_path = os.path.join(_cfg("storage"), file.path)
        if os.path.exists(full_path):
            os.remove(full_path)
        if file.thumbnail:
            thumb_path = os.path.join(_cfg("storage"), file.thumbnail)
            if os.path.exists(thumb_path):
                os.remove(thumb_path)
        db.session.commit()
        return {"success": True, "filename": filename}

    else:
        return {"error": "File doesn't exist or is not belonging to you"}, 400


def get_hashes(f):
    # Backward-compatible wrapper kept for any external imports.
    digest = get_content_hash(f)
    return digest, ""


def get_content_hash(f):
    # Single-pass, URL-safe digest for stable URLs and dedupe.
    f.seek(0)
    digest = hashlib.blake2b(digest_size=20)
    while chunk := f.read(1024 * 1024):
        digest.update(chunk)
    f.seek(0)
    return base64.urlsafe_b64encode(digest.digest()).decode("ascii").rstrip("=")


def extension(filename: str) -> str:
    return Path(filename).suffix.lower()
