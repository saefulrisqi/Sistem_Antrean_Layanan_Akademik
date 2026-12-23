"""Aturan perubahan akun, agen AI, jadwal, dan skema formulir layanan."""

import json
import re
from datetime import date, time

from flask import g
from werkzeug.security import generate_password_hash

from ..core.auth import required
from ..core.errors import ApiError, invalid
from ..core.integration import release

PRIORITIES = ("HIGH", "MEDIUM", "LOW")
ROLES = ("STUDENT", "LECTURER", "OFFICER", "ADMIN")


def form_schema(fields):
    if not isinstance(fields, list):
        invalid("form_schema harus berupa daftar.")
    keys = set()
    for field in fields:
        if not isinstance(field, dict) or not {"key", "label", "type", "required"} <= field.keys():
            invalid("Definisi kolom belum lengkap.")
        key = required(field["key"], 100)
        if key in keys or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            invalid("Nama kolom tidak valid atau ganda.")
        keys.add(key)
        required(field["label"])
        if (
            field["type"]
            not in (
                "text",
                "textarea",
                "number",
                "date",
                "select",
                "checkbox",
                "file",
                "email",
                "integer",
                "boolean",
                "radio",
                "multiselect",
            )
            or type(field["required"]) is not bool
        ):
            invalid("Tipe kolom atau penanda wajib tidak valid.")
        for low, high in (("min", "max"), ("min_length", "max_length")):
            for limit in (low, high):
                if limit not in field:
                    continue
                if low == "min_length":
                    if (
                        type(field[limit]) is not int
                        or field[limit] < 0
                        or field["type"] not in ("text", "email", "textarea")
                    ):
                        invalid("Batas panjang tidak valid.")
                elif field["type"] not in ("integer", "number") or type(field[limit]) not in (
                    int,
                    float,
                ):
                    invalid("Batas angka tidak valid.")
            if low in field and high in field and field[low] > field[high]:
                invalid("Batas minimum melebihi maksimum.")
        if field["type"] in ("select", "radio", "multiselect"):
            options = field.get("options")
            if (
                not isinstance(options, list)
                or not options
                or not all(isinstance(o, str) and o.strip() for o in options)
                or len(set(options)) != len(options)
            ):
                invalid("Pilihan tidak valid.")
    try:
        return json.dumps(fields, allow_nan=False)
    except (TypeError, ValueError):
        invalid("Skema formulir tidak valid.")


def schedule(values, previous):
    for key in ("weekday", "specific_date", "opens_at", "closes_at"):
        if not previous:
            values.setdefault(key, None)
    if values.get("is_closed"):
        if values.get("opens_at") is not None or values.get("closes_at") is not None:
            invalid("Hari libur tidak memiliki jam.")
        values.update(opens_at=None, closes_at=None)
    merged = {**previous, **values}
    day = merged.get("weekday")
    specific = merged.get("specific_date")
    if (day is None) == (specific is None):
        invalid("Pilih hari mingguan atau tanggal khusus.")
    if day is not None and (type(day) is not int or day not in range(1, 8)):
        invalid("Gunakan nomor hari ISO 1 sampai 7.")
    try:
        if specific is not None and date.fromisoformat(specific).isoformat() != specific:
            invalid("Gunakan YYYY-MM-DD.")
        if not merged["is_closed"]:
            for key in ("opens_at", "closes_at"):
                text = merged.get(key)
                if not isinstance(text, str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}", text):
                    invalid("Gunakan HH:MM.")
                time.fromisoformat(text)
            if merged["opens_at"] >= merged["closes_at"]:
                invalid("Jam tutup harus setelah jam buka.")
    except (TypeError, ValueError):
        invalid("Tanggal atau jam tidak valid.")
    values["updated_by"] = g.user["user_id"]


def account(conn, values, previous):
    role = values.get("role_code", previous.get("role_code"))
    if role not in ROLES:
        invalid("Peran tidak valid.")
    user_id = previous.get("user_id")
    if user_id and (
        role != previous["role_code"]
        or values.get("login_id", previous["login_id"]) != previous["login_id"]
    ):
        invalid("Identitas dan peran tetap. Buat akun baru bila diperlukan.")
    if (
        user_id
        and role == "ADMIN"
        and user_id == g.user["user_id"]
        and values.get("is_active") is False
    ):
        invalid("Admin tidak dapat menonaktifkan akunnya sendiri.")
    if user_id == g.user["user_id"] and "password" in values:
        invalid("Gunakan PATCH /me/password untuk kata sandi sendiri.")
    if "password" in values:
        values["password_hash"] = generate_password_hash(required(values.pop("password")))
    if user_id and role == "OFFICER":
        if previous["is_active"] and values.get("is_active") is False:
            return release(conn, user_id, g.user["user_id"])
        if (
            values.get("program_code", previous["program_code"]) != previous["program_code"]
            and conn.execute(
                "SELECT 1 FROM assignments WHERE officer_id=? AND ended_at IS NULL", (user_id,)
            ).fetchone()
        ):
            raise ApiError(409, "INVALID_STATE", "Petugas masih bertugas.")
    return []


def agent(conn, values, previous):
    if values.get("home_priority", previous.get("home_priority")) not in PRIORITIES:
        invalid("Tingkat agen tidak valid.")
    busy = previous and (
        previous["status"] == "BUSY"
        or conn.execute(
            "SELECT 1 FROM assignments WHERE agent_id=? AND ended_at IS NULL",
            (previous["agent_id"],),
        ).fetchone()
    )
    if "status" in values:
        if values["status"] not in ("INACTIVE", "AVAILABLE", "ERROR"):
            invalid("Status BUSY ditentukan penugasan.")
        if busy and values["status"] != "INACTIVE":
            raise ApiError(409, "INVALID_STATE", "Agen masih bertugas.")
        if values["status"] == "INACTIVE":
            if values.get("enabled") is True:
                invalid()
            values["enabled"] = False
        elif values.get("enabled") is False:
            invalid()
        else:
            values["enabled"] = True
    if busy:
        values["status"] = "BUSY"
    elif not values.get("enabled", previous.get("enabled", True)):
        values["status"] = "INACTIVE"
    elif not previous or previous["status"] == "INACTIVE":
        values.setdefault("status", "AVAILABLE")
