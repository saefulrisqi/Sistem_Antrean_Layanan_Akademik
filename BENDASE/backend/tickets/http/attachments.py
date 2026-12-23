"""Unggah dan unduh lampiran setelah memeriksa hak akses."""

from __future__ import annotations

from flask import g, jsonify, request, send_file

from backend.core.audit import log_event
from backend.core.auth import require_roles
from backend.core.db import get_db, next_counter, write_tx
from backend.core.errors import ApiError
from backend.tickets.support.access import can_download_attachment
from backend.tickets.support.records import (
    get_open_assignment,
    get_ticket_or_404,
    record_attachment,
    reset_wait,
)
from backend.tickets.support.responses import build_ticket_dict, serialize_attachment
from backend.tickets.support.storage import (
    cleanup_staged_files,
    resolve_attachment_path,
    stage_upload,
)
from backend.tickets.support.validation import now_jakarta


@require_roles("STUDENT", "LECTURER")
def upload_ticket_attachment(ticket_id: int):
    raw_version = request.form.get("version")
    if raw_version is None or not str(raw_version).strip():
        raise ApiError(422, "VALIDATION_ERROR", "Field version wajib dikirim.")
    try:
        version = int(raw_version)
    except ValueError as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Field version harus bilangan bulat.") from exc
    if version < 1:
        raise ApiError(422, "VALIDATION_ERROR", "Field version minimal 1.")

    file_storage = request.files.get("file")
    if file_storage is None:
        raise ApiError(422, "VALIDATION_ERROR", "Field file wajib disertakan.")

    staged = stage_upload(file_storage)
    try:
        with write_tx() as conn:
            ticket = get_ticket_or_404(conn, ticket_id)
            if ticket["user_id"] != g.user["user_id"]:
                raise ApiError(
                    403, "FORBIDDEN", "Hanya pemilik tiket yang dapat mengunggah lampiran."
                )
            if ticket["version"] != version:
                raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah. Muat ulang data.")
            if ticket["status"] != "WAITING":
                raise ApiError(
                    409,
                    "INVALID_STATE",
                    "Lampiran hanya dapat ditambahkan saat tiket berstatus WAITING.",
                )

            now_iso = now_jakarta()
            new_entry_seq = next_counter(conn, "counter:queue_entry")
            cursor = conn.execute(
                """
                UPDATE tickets
                SET version = version + 1
                WHERE ticket_id = ? AND version = ? AND status = 'WAITING'
                """,
                (ticket_id, version),
            )
            if cursor.rowcount != 1:
                raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")

            reset_wait(conn, ticket_id, now_iso, new_entry_seq)

            attachment_id = record_attachment(conn, ticket_id, g.user["user_id"], staged, now_iso)
            attachment_row = conn.execute(
                """
                SELECT attachment_id, ticket_id, uploaded_by, mime_type, size_bytes, created_at
                FROM attachments
                WHERE attachment_id = ?
                """,
                (attachment_id,),
            ).fetchone()

            log_event(
                conn,
                actor_id=g.user["user_id"],
                ticket_id=ticket_id,
                action="ATTACHMENT_ADDED",
                changes={
                    "attachment_id": attachment_id,
                    "mime_type": staged["mime_type"],
                    "size_bytes": staged["size_bytes"],
                    "entry_seq": new_entry_seq,
                    "from_version": version,
                    "to_version": version + 1,
                },
            )
            ticket_data = build_ticket_dict(conn, ticket_id, viewer=g.user)
    except Exception:
        cleanup_staged_files([staged])
        raise

    result = serialize_attachment(attachment_row)
    result["ticket"] = ticket_data
    return jsonify(result), 201


@require_roles()
def download_attachment(attachment_id: int):
    db = get_db()
    attachment = db.execute(
        """
        SELECT attachment_id, ticket_id, storage_key, mime_type
        FROM attachments
        WHERE attachment_id = ?
        """,
        (attachment_id,),
    ).fetchone()
    if attachment is None:
        raise ApiError(404, "NOT_FOUND", "Lampiran tidak ditemukan.")

    ticket = get_ticket_or_404(db, attachment["ticket_id"])
    open_assignment = get_open_assignment(db, attachment["ticket_id"])
    if not can_download_attachment(ticket, open_assignment, g.user):
        raise ApiError(403, "FORBIDDEN", "Anda tidak diizinkan mengunduh lampiran ini.")

    file_path = resolve_attachment_path(attachment["storage_key"])
    if not file_path.is_file():
        raise ApiError(404, "NOT_FOUND", "Berkas lampiran tidak ditemukan di penyimpanan.")

    extension = file_path.suffix or ""
    response = send_file(
        file_path,
        mimetype=attachment["mime_type"],
        as_attachment=True,
        download_name=f"attachment-{attachment['attachment_id']}{extension}",
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
