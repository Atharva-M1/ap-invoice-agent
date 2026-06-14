import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from app.config import get_settings


def save_invoice_pdf(file_obj: BinaryIO, original_filename: str | None = None) -> Path:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)

    file_id = uuid.uuid4().hex
    suffix = ".pdf"
    if original_filename and original_filename.lower().endswith(".pdf"):
        suffix = ".pdf"
    dest = settings.storage_dir / f"{file_id}{suffix}"

    with dest.open("wb") as out:
        shutil.copyfileobj(file_obj, out)
    return dest


def save_invoice_bytes(data: bytes) -> Path:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)

    file_id = uuid.uuid4().hex
    dest = settings.storage_dir / f"{file_id}.pdf"
    dest.write_bytes(data)
    return dest
