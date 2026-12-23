"""Tabel dan kolom yang boleh diubah admin. Nama tabel SQL selalu berasal dari daftar ini."""

import json

from ..core.auth import required
from ..core.errors import ApiError, invalid
from .resource_rules import PRIORITIES, ROLES, account, agent, form_schema, schedule

RESOURCES = {
    "users": (
        "users",
        "user_id",
        "login_id password role_code display_name program_code is_active",
    ),
    "agents": ("ai_agents", "agent_id", "code home_priority enabled status"),
    "categories": ("categories", "category_id", "name is_active"),
    "services": (
        "services",
        "service_id",
        "category_id role_code name default_priority spm_minutes difficulty success_criteria form_schema requires_officer is_active",
    ),
    "knowledge-base": (
        "knowledge_base",
        "kb_id",
        "service_id title source_ref content answer_template revision is_active",
    ),
    "operational-hours": (
        "operational_hours",
        "schedule_id",
        "weekday specific_date opens_at closes_at is_closed",
    ),
}
FLAGS = {"is_active", "is_closed", "enabled", "requires_officer"}
REASONS = ("ADMIN_REQUEST", "UNAVAILABLE", "OTHER")


def public_record(row):
    item = dict(row)
    item.pop("password_hash", None)
    for key in item.keys() & FLAGS:
        item[key] = bool(item[key])
    for key in ("form_schema", "changes"):
        if key in item:
            item[key] = json.loads(item[key])
    return item


def positive(value):
    if type(value) is not int or not 0 < value < 2**63:
        invalid("Gunakan bilangan bulat positif.")
    return value


def edit_resource(conn, resource, payload, ident):
    """Validasi data admin dan kembalikan hasil, tiket yang dilepas, serta rincian audit."""
    table, pk, fields = RESOURCES[resource]
    allowed = set(fields.split())
    data = payload.copy()
    reason = data.pop("reason", "ADMIN_REQUEST")
    if reason not in REASONS:
        invalid("Gunakan kode alasan ADMIN_REQUEST, UNAVAILABLE atau OTHER.")
    if not data or not data.keys() <= allowed:
        invalid("Periksa nama dan kelengkapan kolom.")
    if ident is not None:
        positive(ident)
        row = conn.execute(f"SELECT * FROM {table} WHERE {pk}=?", (ident,)).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Data tidak ditemukan.")
        previous = public_record(row)
    else:
        previous = {}
        for key, default in {
            "is_active": True,
            "is_closed": False,
            "enabled": True,
            "requires_officer": False,
            "revision": 1,
            "answer_template": None,
        }.items():
            if key in allowed:
                data.setdefault(key, default)
        if allowed - data.keys() - {"status", "weekday", "specific_date", "opens_at", "closes_at"}:
            invalid("Lengkapi semua kolom wajib.")
    for field, value in data.items():
        if field in FLAGS:
            if type(value) is not bool:
                invalid("Gunakan true atau false.")
        elif field in ("category_id", "service_id", "revision", "spm_minutes"):
            positive(value)
        elif field == "form_schema":
            data[field] = form_schema(value)
        elif field in ("weekday", "specific_date", "opens_at", "closes_at", "password"):
            continue
        elif field != "answer_template" or value is not None:
            data[field] = required(
                value, 50000 if field in ("content", "answer_template", "success_criteria") else 512
            ).strip()
    released = []
    if resource == "users":
        released = account(conn, data, previous)
    elif resource == "agents":
        agent(conn, data, previous)
    elif resource == "operational-hours":
        schedule(data, previous)
    elif resource == "services":
        merged = {**previous, **data}
        if merged["default_priority"] not in PRIORITIES or merged["role_code"] not in ROLES[:2]:
            invalid("Peran atau prioritas layanan tidak valid.")
    elif resource == "knowledge-base" and previous and data.keys() != {"is_active"}:
        # Pertahankan rujukan jawaban lama dengan membuat revisi baru.
        if "revision" in data or "service_id" in data or "source_ref" in data:
            invalid("Gunakan POST untuk sumber berbeda. Nomor revisi PATCH otomatis.")
        latest = conn.execute(
            "SELECT max(revision) FROM knowledge_base WHERE service_id=? AND source_ref=?",
            (previous["service_id"], previous["source_ref"]),
        ).fetchone()[0]
        if previous["revision"] != latest:
            raise ApiError(409, "STALE_VERSION", "Gunakan revisi terbaru.")
        conn.execute("UPDATE knowledge_base SET is_active=0 WHERE kb_id=?", (ident,))
        data = {**previous, **data, "revision": latest + 1}
        del data["kb_id"]
        ident = None
    if ident is None:
        columns = ",".join(data)
        params = ",".join("?" for _ in data)
        ident = conn.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({params})", tuple(data.values())
        ).lastrowid
    else:
        updates = ",".join(f"{col}=?" for col in data)
        conn.execute(f"UPDATE {table} SET {updates} WHERE {pk}=?", (*data.values(), ident))
    item = public_record(conn.execute(f"SELECT * FROM {table} WHERE {pk}=?", (ident,)).fetchone())
    return item, released, {pk: ident, "reason": reason, **{k: item[k] for k in data if k in item}}
