"""Pengajuan, daftar tiket milik pemohon, detail, dan perubahan formulir."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from flask import g, jsonify, request

from backend.core.audit import log_event
from backend.core.auth import require_roles
from backend.core.db import get_db, next_counter, write_tx
from backend.core.errors import ApiError
from backend.tickets.support.access import can_access_ticket_detail
from backend.tickets.support.forms import validate_form_data
from backend.tickets.support.records import (
    check_quota_and_duplicate,
    check_version,
    get_open_assignment,
    get_ticket_or_404,
    record_attachment,
    reset_wait,
)
from backend.tickets.support.responses import build_ticket_dict
from backend.tickets.support.storage import cleanup_staged_files, stage_upload
from backend.tickets.support.validation import (
    PRIORITY_PREFIX,
    TERMINAL_STATUSES,
    get_json_body,
    get_page_param,
    now_jakarta,
    parse_json_value,
    require_int,
    require_non_empty_str,
    validate_json,
)


def _extract_create_payload_and_files() -> tuple[dict[str, Any], list[Any]]:
    if request.content_type and "multipart/form-data" in request.content_type.lower():
        raw_payload = request.form.get("payload")
        if not raw_payload:
            raise ApiError(
                422,
                "VALIDATION_ERROR",
                "Field 'payload' JSON wajib disertakan pada unggahan multipart.",
            )
        try:
            payload = json.loads(raw_payload)
        except json.JSONDecodeError as exc:
            raise ApiError(422, "VALIDATION_ERROR", "Field 'payload' bukan JSON valid.") from exc
        if not isinstance(payload, dict):
            raise ApiError(422, "VALIDATION_ERROR", "Field 'payload' harus objek JSON.")
        files = [f for f in request.files.getlist("file") if f and f.filename]
        return validate_json(payload), files
    return get_json_body(), []


@require_roles("STUDENT", "LECTURER")
def create_ticket():
    payload, raw_files = _extract_create_payload_and_files()
    service_id = require_int(payload.get("service_id"), "service_id", min_value=1)
    description = require_non_empty_str(payload.get("description"), "description", max_length=5000)
    if payload.keys() - {"service_id", "description", "form_data"}:
        raise ApiError(422, "VALIDATION_ERROR", "Kolom pengajuan tidak dikenal.")
    raw_form_data = payload.get("form_data", {})

    staged_files: list[dict[str, Any]] = []
    try:
        for file_storage in raw_files:
            staged_files.append(stage_upload(file_storage))

        with write_tx() as conn:
            service = _get_service_for_user(conn, service_id)
            validated_form = validate_form_data(
                service["form_schema"],
                raw_form_data,
                has_attachments=len(staged_files) > 0,
            )

            check_quota_and_duplicate(conn, user_id=g.user["user_id"], service_id=service_id)

            ticket_id, ticket_number, now_iso = _insert_waiting_ticket(
                conn, service, description, validated_form
            )
            for item in staged_files:
                record_attachment(conn, ticket_id, g.user["user_id"], item, now_iso)

            log_event(
                conn,
                actor_id=g.user["user_id"],
                ticket_id=ticket_id,
                action="TICKET_CREATED",
                changes={
                    "ticket_number": ticket_number,
                    "service_id": service_id,
                    "initial_priority": service["default_priority"],
                    "status": "WAITING",
                    "attachment_count": len(staged_files),
                    "version": 1,
                },
            )

            created = build_ticket_dict(conn, ticket_id, viewer=g.user)
    except Exception:
        cleanup_staged_files(staged_files)
        raise

    return jsonify(created), 201


def _get_service_for_user(conn, service_id):
    service = conn.execute(
        """
        SELECT service_id, category_id, role_code, default_priority, form_schema, is_active
        FROM services
        WHERE service_id = ? AND EXISTS (
            SELECT 1 FROM categories c WHERE c.category_id=services.category_id AND c.is_active=1)
        """,
        (service_id,),
    ).fetchone()
    if service is None or not service["is_active"]:
        raise ApiError(422, "VALIDATION_ERROR", "Layanan tidak ditemukan atau sedang nonaktif.")
    if service["role_code"] != g.user["role_code"]:
        raise ApiError(403, "FORBIDDEN", "Layanan ini tidak tersedia untuk peran Anda.")

    return service


def _insert_waiting_ticket(conn, service, description, validated_form):
    """Terbitkan nomor tetap dan masukkan tiket ke antrean di transaksi yang sama."""
    service_id = service["service_id"]
    priority = service["default_priority"]
    prefix = PRIORITY_PREFIX.get(priority)
    if prefix is None:
        raise ApiError(422, "VALIDATION_ERROR", "Prioritas awal layanan tidak valid.")

    number = next_counter(conn, f"counter:ticket:{prefix}")
    ticket_number = f"{prefix}{number:03d}"
    entry_seq = next_counter(conn, "counter:queue_entry")
    now_iso = now_jakarta()

    try:
        cursor = conn.execute(
            """
            INSERT INTO tickets (
                ticket_number, user_id, service_id, program_code,
                description, form_data, initial_priority, current_priority,
                status, version, created_at, started_at, completed_at, cancelled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'WAITING', 1, ?, NULL, NULL, NULL)
            """,
            (
                ticket_number,
                g.user["user_id"],
                service_id,
                g.user["program_code"],
                description,
                json.dumps(validated_form, ensure_ascii=False),
                priority,
                priority,
                now_iso,
            ),
        )
        ticket_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError as exc:
        if "tickets.user_id, tickets.service_id" not in str(exc):
            raise
        raise ApiError(
            409,
            "DUPLICATE_SERVICE",
            "Terjadi konflik pengajuan layanan aktif atau nomor tiket.",
        ) from exc

    conn.execute(
        """
        INSERT INTO queues (ticket_id, queue_entered_at, aging_started_at, entry_seq, estimated_wait)
        VALUES (?, ?, ?, ?, NULL)
        """,
        (ticket_id, now_iso, now_iso, entry_seq),
    )

    return ticket_id, ticket_number, now_iso


@require_roles("STUDENT", "LECTURER")
def list_my_tickets():
    scope = (request.args.get("scope") or "active").strip().lower()
    if scope not in ("active", "history", "all"):
        raise ApiError(422, "VALIDATION_ERROR", "Parameter scope harus active, history, atau all.")
    page, page_size, offset = get_page_param()

    db = get_db()
    user_id = g.user["user_id"]
    placeholders = ",".join("?" for _ in TERMINAL_STATUSES)

    where = "WHERE user_id = ?"
    params: list[Any] = [user_id]
    if scope == "active":
        where += f" AND status NOT IN ({placeholders})"
        params.extend(TERMINAL_STATUSES)
    elif scope == "history":
        where += f" AND status IN ({placeholders})"
        params.extend(TERMINAL_STATUSES)

    total = db.execute(f"SELECT COUNT(*) AS cnt FROM tickets {where}", params).fetchone()["cnt"]
    id_rows = db.execute(
        f"""
        SELECT ticket_id FROM tickets
        {where}
        ORDER BY created_at DESC, ticket_id DESC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    items = [build_ticket_dict(db, r["ticket_id"], viewer=g.user) for r in id_rows]
    return jsonify({"items": items, "page": page, "total": total}), 200


@require_roles()
def get_ticket_detail(ticket_id: int):
    db = get_db()
    ticket = get_ticket_or_404(db, ticket_id)
    open_assignment = get_open_assignment(db, ticket_id)
    if not can_access_ticket_detail(ticket, open_assignment, g.user):
        raise ApiError(403, "FORBIDDEN", "Anda tidak memiliki akses ke detail tiket ini.")
    return jsonify(build_ticket_dict(db, ticket_id, viewer=g.user, include_detail=True)), 200


@require_roles("STUDENT", "LECTURER")
def edit_ticket(ticket_id: int):
    payload = get_json_body()
    if not (payload.keys() & {"description", "form_data"}) or payload.keys() - {
        "description",
        "form_data",
        "version",
        "service_id",
    }:
        raise ApiError(422, "VALIDATION_ERROR", "Kirim description atau form_data dan version.")
    if "service_id" in payload:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Jenis layanan tidak dapat diubah saat edit. Batalkan dan ajukan tiket baru.",
        )

    with write_tx() as conn:
        ticket = get_ticket_or_404(conn, ticket_id)
        if ticket["user_id"] != g.user["user_id"]:
            raise ApiError(403, "FORBIDDEN", "Hanya pemilik tiket yang dapat mengedit.")
        version = check_version(ticket, payload)
        if ticket["status"] != "WAITING":
            raise ApiError(409, "INVALID_STATE", "Tiket hanya dapat diedit saat status WAITING.")

        new_description = (
            require_non_empty_str(payload["description"], "description", max_length=5000)
            if "description" in payload
            else ticket["description"]
        )
        raw_form_data = (
            payload["form_data"]
            if "form_data" in payload
            else parse_json_value(ticket["form_data"], default={})
        )
        attachment_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM attachments WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()["cnt"]
        validated_form = validate_form_data(
            ticket["form_schema"],
            raw_form_data,
            has_attachments=attachment_count > 0,
        )

        now_iso = now_jakarta()
        new_entry_seq = next_counter(conn, "counter:queue_entry")

        cursor = conn.execute(
            """
            UPDATE tickets
            SET description = ?, form_data = ?, version = version + 1
            WHERE ticket_id = ? AND version = ? AND status = 'WAITING'
            """,
            (new_description, json.dumps(validated_form, ensure_ascii=False), ticket_id, version),
        )
        if cursor.rowcount != 1:
            raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")

        reset_wait(conn, ticket_id, now_iso, new_entry_seq)

        log_event(
            conn,
            actor_id=g.user["user_id"],
            ticket_id=ticket_id,
            action="TICKET_EDITED",
            changes={
                "entry_seq": new_entry_seq,
                "current_priority": ticket["current_priority"],
                "from_version": version,
                "to_version": version + 1,
            },
        )
        updated = build_ticket_dict(conn, ticket_id, viewer=g.user)

    return jsonify(updated), 200
