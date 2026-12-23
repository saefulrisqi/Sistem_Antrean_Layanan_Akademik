"""Bentuk data untuk API. Ringkasan petugas lain tidak memuat isi pribadi."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.core.errors import ApiError
from backend.tickets.support.access import compute_allowed_actions
from backend.tickets.support.records import get_open_assignment
from backend.tickets.support.validation import parse_json_value


def serialize_attachment(row: sqlite3.Row) -> dict[str, Any]:
    """Serialisasi metadata lampiran tanpa mengekspos storage_key atau path fisik."""
    return {
        "attachment_id": row["attachment_id"],
        "ticket_id": row["ticket_id"],
        "uploaded_by": row["uploaded_by"],
        "mime_type": row["mime_type"],
        "size_bytes": row["size_bytes"],
        "created_at": row["created_at"],
    }


def serialize_message(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "message_id": row["message_id"],
        "ticket_id": row["ticket_id"],
        "sender_id": row["sender_id"],
        "assignment_id": row["assignment_id"],
        "kb_id": row["kb_id"],
        "source": row["source"],
        "body": row["body"],
        "created_at": row["created_at"],
    }


def build_ticket_dict(
    conn: sqlite3.Connection,
    ticket_id: int,
    *,
    viewer: dict[str, Any] | None = None,
    include_detail: bool = False,
) -> dict[str, Any]:
    """Susun representasi dict tiket sesuai kontrak API.md."""
    row = conn.execute(
        """
        SELECT
            t.ticket_id,
            t.ticket_number,
            t.user_id,
            s.category_id,
            t.service_id,
            t.program_code,
            t.description,
            t.form_data,
            t.initial_priority,
            t.current_priority,
            t.status,
            t.version,
            t.created_at,
            t.started_at,
            t.completed_at,
            t.cancelled_at,
            q.queue_entered_at,
            q.aging_started_at,
            q.estimated_wait
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        LEFT JOIN queues q ON q.ticket_id = t.ticket_id
        WHERE t.ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")

    open_assignment = get_open_assignment(conn, ticket_id)
    is_waiting = row["status"] == "WAITING"

    attachment_rows = conn.execute(
        """
        SELECT attachment_id, ticket_id, uploaded_by, mime_type, size_bytes, created_at
        FROM attachments
        WHERE ticket_id = ?
        ORDER BY created_at ASC, attachment_id ASC
        """,
        (ticket_id,),
    ).fetchall()

    data: dict[str, Any] = {
        "ticket_id": row["ticket_id"],
        "ticket_number": row["ticket_number"],
        "user_id": row["user_id"],
        "category_id": row["category_id"],
        "service_id": row["service_id"],
        "program_code": row["program_code"],
        "description": row["description"],
        "form_data": parse_json_value(row["form_data"], default={}),
        "initial_priority": row["initial_priority"],
        "current_priority": row["current_priority"],
        "status": row["status"],
        "created_at": row["created_at"],
        "queue_entered_at": row["queue_entered_at"] if is_waiting else None,
        "aging_started_at": row["aging_started_at"] if is_waiting else None,
        "estimated_wait": row["estimated_wait"] if is_waiting else None,
        "assigned_agent": open_assignment["agent_id"] if open_assignment else None,
        "assigned_officer": open_assignment["officer_id"] if open_assignment else None,
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "cancelled_at": row["cancelled_at"],
        "version": row["version"],
        "allowed_actions": compute_allowed_actions(row, open_assignment, viewer),
        "attachments": [serialize_attachment(attachment) for attachment in attachment_rows],
    }

    if include_detail:
        rating_row = conn.execute(
            """
            SELECT ticket_id, user_id, score, comment, updated_at
            FROM ratings
            WHERE ticket_id = ?
            """,
            (ticket_id,),
        ).fetchone()
        data["rating"] = dict(rating_row) if rating_row else None

        history_rows = conn.execute(
            """
            SELECT log_id, actor_id, ticket_id, action, changes, created_at
            FROM activity_logs
            WHERE ticket_id = ? AND action NOT IN ('MESSAGE_SENT','RATING_UPDATED','RATING_CREATED')
            ORDER BY created_at ASC, log_id ASC
            """,
            (ticket_id,),
        ).fetchall()
        data["status_history"] = [
            {
                "log_id": h["log_id"],
                "actor_id": h["actor_id"],
                "action": h["action"],
                "changes": parse_json_value(h["changes"], default={}),
                "created_at": h["created_at"],
            }
            for h in history_rows
        ]

    return data


def build_redacted_officer_summary(ticket_row: sqlite3.Row) -> dict[str, Any]:
    """Ringkasan tiket satu prodi bagi petugas yang bukan penanggung jawab aktif."""
    return {
        "ticket_id": ticket_row["ticket_id"],
        "ticket_number": ticket_row["ticket_number"],
        "category_id": ticket_row["category_id"],
        "service_id": ticket_row["service_id"],
        "program_code": ticket_row["program_code"],
        "initial_priority": ticket_row["initial_priority"],
        "current_priority": ticket_row["current_priority"],
        "status": ticket_row["status"],
        "created_at": ticket_row["created_at"],
        "started_at": ticket_row["started_at"],
        "completed_at": ticket_row["completed_at"],
        "version": ticket_row["version"],
        "is_assigned_to_me": False,
    }
