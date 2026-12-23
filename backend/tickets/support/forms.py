"""Cocokkan isian pemohon dengan skema layanan yang dipilih."""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

from backend.core.errors import ApiError
from backend.tickets.support.validation import parse_json_value, require_int


def _parse_schema(raw_schema: Any) -> tuple[list[dict[str, Any]], bool]:
    parsed = parse_json_value(raw_schema, default=[])
    attachment_required = False
    if isinstance(parsed, dict):
        attachment_required = bool(parsed.get("attachment_required", False))
        fields = parsed.get("fields", [])
        if not isinstance(fields, list):
            raise ApiError(422, "VALIDATION_ERROR", "Skema formulir layanan tidak valid.")
        return fields, attachment_required
    if isinstance(parsed, list):
        return parsed, attachment_required
    raise ApiError(422, "VALIDATION_ERROR", "Skema formulir layanan tidak valid.")


def _is_empty_value(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and not val.strip():
        return True
    if isinstance(val, list) and len(val) == 0:
        return True
    return False


def validate_form_data(
    raw_schema: Any,
    form_data: Any,
    *,
    has_attachments: bool = False,
) -> dict[str, Any]:
    """Validasi form_data terhadap form_schema layanan sesuai LAYANAN.md."""
    if not isinstance(form_data, dict):
        raise ApiError(422, "VALIDATION_ERROR", "Kolom form_data harus berupa objek JSON.")

    fields, attachment_required = _parse_schema(raw_schema)
    if attachment_required and not has_attachments:
        raise ApiError(422, "VALIDATION_ERROR", "Layanan ini mewajibkan lampiran.")

    allowed_keys: set[str] = set()
    validated: dict[str, Any] = {}

    for field in fields:
        if not isinstance(field, dict) or not field.get("key"):
            raise ApiError(422, "VALIDATION_ERROR", "Definisi kolom form_schema tidak valid.")
        key = str(field["key"])
        field_type = str(field.get("type", "text")).lower()
        required = bool(field.get("required", False))

        if field_type == "file":
            if required and not has_attachments:
                raise ApiError(
                    422,
                    "VALIDATION_ERROR",
                    f"Lampiran wajib untuk kolom {field.get('label', key)}.",
                )
            continue

        allowed_keys.add(key)
        value = form_data.get(key)
        if _is_empty_value(value):
            if required:
                raise ApiError(
                    422,
                    "VALIDATION_ERROR",
                    f"Kolom formulir '{key}' wajib diisi.",
                )
            continue

        validated[key] = _validate_field(field, key, field_type, value)

    unknown_keys = set(form_data.keys()) - allowed_keys
    if unknown_keys:
        joined = ", ".join(sorted(unknown_keys))
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            f"Kolom formulir tidak dikenali: {joined}.",
        )

    return validated


def _validate_field(field, key, field_type, value):
    """Periksa isi satu kolom setelah syarat wajib dan lampiran terpenuhi."""
    if field_type in ("text", "string", "textarea", "email"):
        if not isinstance(value, str):
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' harus berupa teks.")
        cleaned = value.strip()
        if field_type == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cleaned):
            raise ApiError(422, "VALIDATION_ERROR", "Alamat email tidak valid.")
        min_length = field.get("min_length")
        max_length = field.get("max_length")
        if min_length is not None and len(cleaned) < int(min_length):
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' minimal {min_length} karakter.")
        if max_length is not None and len(cleaned) > int(max_length):
            raise ApiError(
                422, "VALIDATION_ERROR", f"Kolom '{key}' maksimal {max_length} karakter."
            )
        return cleaned

    if field_type in ("integer", "int"):
        return require_int(
            value,
            f"form_data.{key}",
            min_value=field.get("min"),
            max_value=field.get("max"),
        )

    if field_type == "number":
        if type(value) not in (float, int) or (
            isinstance(value, float) and not math.isfinite(value)
        ):
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' harus berupa angka.")
        if field.get("min") is not None and value < field["min"]:
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' minimal {field['min']}.")
        if field.get("max") is not None and value > field["max"]:
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' maksimal {field['max']}.")
        return value

    if field_type in ("boolean", "bool", "checkbox"):
        if not isinstance(value, bool):
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' harus boolean.")
        return value

    if field_type in ("select", "radio", "enum"):
        options = field.get("options")
        if not isinstance(options, list) or value not in options:
            raise ApiError(
                422, "VALIDATION_ERROR", f"Nilai kolom '{key}' tidak termasuk pilihan sah."
            )
        return value

    if field_type == "multiselect":
        options = field.get("options")
        if not isinstance(value, list) or not isinstance(options, list):
            raise ApiError(422, "VALIDATION_ERROR", f"Kolom '{key}' harus berupa daftar pilihan.")
        for item in value:
            if item not in options:
                raise ApiError(422, "VALIDATION_ERROR", f"Nilai '{item}' pada '{key}' tidak sah.")
        return value

    if field_type == "date":
        if not isinstance(value, str):
            raise ApiError(
                422, "VALIDATION_ERROR", f"Kolom '{key}' harus berupa tanggal YYYY-MM-DD."
            )
        try:
            if date.fromisoformat(value.strip()).isoformat() != value.strip():
                raise ValueError
        except ValueError as exc:
            raise ApiError(
                422, "VALIDATION_ERROR", f"Kolom '{key}' bukan tanggal YYYY-MM-DD yang valid."
            ) from exc
        return value.strip()

    raise ApiError(422, "VALIDATION_ERROR", "Tipe formulir tidak didukung.")
