"""Periksa isi berkas dan simpan dengan nama acak di direktori privat."""

from __future__ import annotations

import re
import secrets
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

from flask import current_app
from werkzeug.datastructures import FileStorage

from backend.core.errors import ApiError

DEFAULT_MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024
DEFAULT_ALLOWED_MIMES = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "text/plain": ".txt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}

_SAFE_KEY_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _check_magic_bytes(content: bytes, mime_type: str) -> bool:
    if mime_type == "application/pdf":
        return content.startswith(b"%PDF-")
    if mime_type == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if mime_type == "image/jpeg":
        return content.startswith(b"\xff\xd8\xff")
    if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                return {"[Content_Types].xml", "word/document.xml"}.issubset(archive.namelist())
        except zipfile.BadZipFile:
            return False
    if mime_type == "text/plain":
        if b"\x00" in content:
            return False
        try:
            content.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return True


def _get_upload_dir() -> Path:
    folder = current_app.config.get("UPLOAD_FOLDER")
    if not folder:
        raise ApiError(
            503,
            "SERVICE_UNAVAILABLE",
            "Penyimpanan lampiran belum dikonfigurasi.",
        )
    upload_dir = Path(folder).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def stage_upload(file_storage: FileStorage) -> dict[str, Any]:
    """Validasi dan tulis sementara berkas lampiran dengan nama acak di UPLOAD_FOLDER."""
    if not file_storage or not file_storage.filename:
        raise ApiError(422, "VALIDATION_ERROR", "Berkas lampiran wajib dipilih.")

    allowed_mimes: dict[str, str] = current_app.config.get(
        "ALLOWED_ATTACHMENT_MIMES", DEFAULT_ALLOWED_MIMES
    )
    max_bytes = int(current_app.config.get("MAX_ATTACHMENT_BYTES", DEFAULT_MAX_ATTACHMENT_BYTES))

    raw_mime = (file_storage.mimetype or "").split(";")[0].strip().lower()
    if raw_mime not in allowed_mimes:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Jenis berkas '{raw_mime or 'unknown'}' tidak diizinkan.",
        )

    data = file_storage.stream.read(max_bytes + 1)
    size_bytes = len(data)
    if size_bytes == 0:
        raise ApiError(422, "VALIDATION_ERROR", "Berkas lampiran kosong.")
    if size_bytes > max_bytes:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Ukuran berkas melebihi batas {max_bytes} byte.",
        )
    if not _check_magic_bytes(data, raw_mime):
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Isi berkas tidak sesuai dengan jenis MIME yang dikirim.",
        )

    extension = allowed_mimes[raw_mime]
    storage_key = f"{secrets.token_hex(16)}{extension}"
    target_path = _get_upload_dir() / storage_key
    try:
        with target_path.open("xb") as dest:
            dest.write(data)
    except FileExistsError:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Coba unggah kembali.")
    except OSError as exc:
        cleanup_staged_files([{"path": target_path}])
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Lampiran gagal disimpan.") from exc

    return {
        "storage_key": storage_key,
        "mime_type": raw_mime,
        "size_bytes": size_bytes,
        "path": target_path,
    }


def cleanup_staged_files(staged_files: list[dict[str, Any]]) -> None:
    """Hapus berkas sementara jika transaksi basis data gagal."""
    for item in staged_files:
        path = item.get("path")
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass


def resolve_attachment_path(storage_key: str) -> Path:
    """Ambil path absolut yang aman di dalam UPLOAD_FOLDER."""
    if not storage_key or not _SAFE_KEY_RE.fullmatch(storage_key) or ".." in storage_key:
        raise ApiError(404, "NOT_FOUND", "Lampiran tidak ditemukan.")
    base_dir = _get_upload_dir()
    resolved = (base_dir / storage_key).resolve()
    if not resolved.is_relative_to(base_dir):
        raise ApiError(404, "NOT_FOUND", "Lampiran tidak ditemukan.")
    return resolved
