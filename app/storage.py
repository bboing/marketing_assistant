"""원본·생성 파일 보관. MVP 는 로컬 디스크 — 인터페이스(save/load)만 유지하면 S3·MinIO 로 교체 가능."""
import os
import uuid

from app.config import settings


def save(data: bytes, suffix: str) -> str:
    os.makedirs(settings.BLOB_DIR, exist_ok=True)
    name = f"{uuid.uuid4().hex}{suffix}"
    with open(os.path.join(settings.BLOB_DIR, name), "wb") as f:
        f.write(data)
    return name


def load(blob_path: str) -> bytes:
    root = os.path.realpath(settings.BLOB_DIR)
    full = os.path.realpath(os.path.join(root, blob_path))
    if os.path.commonpath([root, full]) != root:      # 경로 이탈 차단
        raise ValueError("invalid blob path")
    with open(full, "rb") as f:
        return f.read()
