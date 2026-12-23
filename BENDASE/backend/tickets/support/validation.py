"""Aturan nilai dasar, waktu WIB, halaman dan data JSON."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from flask import current_app, request

from backend.core.db import WIB as JAKARTA_TZ
from backend.core.errors import ApiError

ACTIVE_STATUSES = (
    "WAITING",
    "AI_PROCESSING",
    "AI_RESPONDED",
    "ESCALATED",
    "HUMAN_PROCESSING",
)
TERMINAL_STATUSES = ("COMPLETED", "CANCELLED")
PRIORITY_PREFIX = {"HIGH": "A", "MEDIUM": "B", "LOW": "C"}
PRIORITY_RANK = {"HIGH": 1, "MEDIUM": 2, "LOW": 3}
VALID_PRIORITIES = tuple(PRIORITY_PREFIX.keys())
QUOTA_LIMIT = 3
DEFAULT_PAGE_SIZE = 50


def now_jakarta(value: datetime | str | None = None) -> str:
    """Format waktu sebagai ISO 8601 berzona Asia/Jakarta."""
    if value is None:
        dt = datetime.now(JAKARTA_TZ)
    elif isinstance(value, str):
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=JAKARTA_TZ)
        else:
            dt = dt.astimezone(JAKARTA_TZ)
    elif isinstance(value, datetime):
        if value.tzinfo is None:
            dt = value.replace(tzinfo=JAKARTA_TZ)
        else:
            dt = value.astimezone(JAKARTA_TZ)
    else:
        raise ApiError(422, "VALIDATION_ERROR", "Format waktu tidak valid.")
    return dt.isoformat(timespec="seconds")


def validate_iso_tz(value: Any, field_name: str) -> str:
    """Validasi string waktu ISO 8601 yang wajib menyertakan zona waktu."""
    if not isinstance(value, str) or not value.strip():
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} wajib berupa teks ISO 8601 berzona waktu.",
        )
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} bukan format ISO 8601 yang valid.",
        ) from exc
    if dt.tzinfo is None:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} wajib menyertakan zona waktu.",
        )
    return dt.astimezone(JAKARTA_TZ).isoformat(timespec="seconds")


def require_int(
    value: Any,
    field_name: str,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
) -> int:
    """Validasi integer ketat (menolak bool dan tipe non-int)."""
    if type(value) is not int or not -(2**63) <= value < 2**63:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} wajib berupa bilangan bulat.",
        )
    if min_value is not None and value < min_value:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} minimal {min_value}.",
        )
    if max_value is not None and value > max_value:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} maksimal {max_value}.",
        )
    return value


def require_non_empty_str(
    value: Any,
    field_name: str,
    *,
    max_length: int | None = None,
) -> str:
    """Validasi teks wajib tidak kosong setelah di-strip."""
    if not isinstance(value, str):
        raise ApiError(422, "VALIDATION_ERROR", f"Kolom {field_name} wajib berupa teks.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Teks tidak valid.") from exc
    cleaned = value.strip()
    if not cleaned:
        raise ApiError(422, "VALIDATION_ERROR", f"Kolom {field_name} tidak boleh kosong.")
    if max_length is not None and len(cleaned) > max_length:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} maksimal {max_length} karakter.",
        )
    return cleaned


def optional_str(value: Any, field_name: str, *, max_length: int = 1000) -> str | None:
    """Validasi teks opsional; string kosong dinormalisasi ke None."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiError(422, "VALIDATION_ERROR", f"Kolom {field_name} harus berupa teks.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Teks tidak valid.") from exc
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom {field_name} maksimal {max_length} karakter.",
        )
    return cleaned


def parse_json_value(raw: Any, default: Any = None) -> Any:
    """Parse kolom JSON teks dari SQLite."""
    if raw is None:
        return default
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default
    return default


def get_page_param() -> tuple[int, int, int]:
    """Ambil parameter paginasi page dan kembalikan (page, page_size, offset)."""
    raw_page = request.args.get("page", "1")
    try:
        page = int(raw_page)
    except ValueError as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Parameter page harus bilangan bulat.") from exc
    if not 1 <= page <= 10**10:
        raise ApiError(422, "VALIDATION_ERROR", "Parameter page minimal 1.")
    try:
        page_size = int(
            request.args.get("per_page", current_app.config.get("PAGE_SIZE", DEFAULT_PAGE_SIZE))
        )
    except ValueError as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Parameter per_page tidak valid.") from exc
    if page_size < 1:
        raise ApiError(422, "VALIDATION_ERROR", "Parameter per_page minimal 1.")
    page_size = min(page_size, 100)
    return page, page_size, (page - 1) * page_size


def validate_json(data):
    try:
        json.dumps(data, allow_nan=False, ensure_ascii=False).encode("utf-8")
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ApiError(422, "VALIDATION_ERROR", "JSON tidak valid.") from exc
    return data


def get_json_body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(422, "VALIDATION_ERROR", "Body permintaan harus berupa objek JSON.")
    return validate_json(data)
