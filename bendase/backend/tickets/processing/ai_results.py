"""Simpan satu jawaban yang sah atau alihkan kasus ke petugas manusia."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.core.audit import log_event
from backend.core.errors import ApiError
from backend.tickets.support.records import create_notification, require_transaction
from backend.tickets.support.responses import build_ticket_dict
from backend.tickets.support.validation import (
    now_jakarta,
    require_int,
    require_non_empty_str,
)


def finish_ai(
    conn: sqlite3.Connection,
    *,
    assignment_id: int,
    result: dict[str, Any],
) -> dict[str, Any]:
    """Validasi dan simpan satu hasil AI/TEMPLATE atau pengalihan ESCALATE."""
    require_transaction(conn)
    assignment_id = require_int(assignment_id, "assignment_id", min_value=1)
    if not isinstance(result, dict):
        raise ApiError(422, "VALIDATION_ERROR", "Hasil AI harus berupa dict.")

    if (
        "assignment_id" in result
        and require_int(result["assignment_id"], "assignment_id", min_value=1) != assignment_id
    ):
        raise ApiError(
            409,
            "INVALID_STATE",
            "Nomor assignment_id pada hasil tidak cocok dengan penugasan aktif.",
        )

    assignment, ticket = _load_active_task(conn, assignment_id)
    ticket_id = ticket["ticket_id"]
    agent_id = assignment["agent_id"]
    kind = result.get("kind")
    if kind not in ("AI", "TEMPLATE", "ESCALATE"):
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Nilai kind harus AI, TEMPLATE, atau ESCALATE.",
        )

    now_iso = now_jakarta()
    if kind in ("AI", "TEMPLATE"):
        kb_id = _store_answer(conn, ticket, assignment_id, kind, result, now_iso)
        reason = None
        outcome = kind
        status = "AI_RESPONDED"
        notification = "AI_RESPONDED"
        action = "AI_FINISHED"
        details = {"kind": kind, "kb_id": kb_id}
    else:
        reason = require_non_empty_str(result.get("reason"), "reason", max_length=500)
        outcome = "ESCALATED"
        status = "ESCALATED"
        notification = "TICKET_ESCALATED"
        action = "AI_ESCALATED"
        details = {"reason": reason}

    # Kedua jalur menutup tugas AI. Tiket masih aktif sampai pemohon atau petugas menyelesaikannya.
    conn.execute(
        """
        UPDATE assignments
        SET ended_at = ?, outcome = ?, reason = ?
        WHERE assignment_id = ? AND ended_at IS NULL
        """,
        (now_iso, outcome, reason, assignment_id),
    )
    conn.execute(
        """
        UPDATE ai_agents
        SET status = CASE WHEN enabled = 1 THEN 'AVAILABLE' ELSE 'INACTIVE' END
        WHERE agent_id = ?
        """,
        (agent_id,),
    )
    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = ?, version = version + 1
        WHERE ticket_id = ? AND version = ? AND status='AI_PROCESSING'
        """,
        (status, ticket_id, ticket["version"]),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Status tiket sudah berubah.")
    create_notification(
        conn,
        user_id=ticket["user_id"],
        ticket_id=ticket_id,
        event_type=notification,
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=None,
        ticket_id=ticket_id,
        action=action,
        changes={
            "assignment_id": assignment_id,
            "agent_id": agent_id,
            **details,
            "from_status": "AI_PROCESSING",
            "to_status": status,
            "from_version": ticket["version"],
            "to_version": ticket["version"] + 1,
        },
    )
    return build_ticket_dict(conn, ticket_id)


def _load_active_task(conn, assignment_id):
    assignment = conn.execute(
        """
        SELECT assignment_id, ticket_id, agent_id, officer_id, ended_at
        FROM assignments
        WHERE assignment_id = ?
        """,
        (assignment_id,),
    ).fetchone()
    if assignment is None:
        raise ApiError(404, "NOT_FOUND", "Penugasan tidak ditemukan.")
    if assignment["agent_id"] is None:
        raise ApiError(409, "INVALID_STATE", "Penugasan ini bukan penugasan AI.")
    if assignment["ended_at"] is not None:
        raise ApiError(409, "INVALID_STATE", "Penugasan AI ini sudah selesai.")

    ticket_id = assignment["ticket_id"]
    ticket = conn.execute(
        """
        SELECT t.ticket_id, t.user_id, t.service_id, t.status, t.version, s.requires_officer
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        WHERE t.ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if ticket is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")
    if ticket["status"] != "AI_PROCESSING":
        raise ApiError(409, "INVALID_STATE", "Tiket tidak sedang diproses AI.")

    return assignment, ticket


def _store_answer(conn, ticket, assignment_id, kind, result, now_iso):
    """Simpan satu jawaban dengan rujukan aktif yang sesuai dengan layanan tiket."""
    ticket_id = ticket["ticket_id"]
    if ticket["requires_officer"]:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Layanan ini mewajibkan petugas manusia dan tidak boleh dijawab AI.",
        )

    existing = conn.execute(
        """
        SELECT message_id FROM messages
        WHERE ticket_id = ? AND source IN ('AI', 'TEMPLATE')
        LIMIT 1
        """,
        (ticket_id,),
    ).fetchone()
    if existing is not None:
        raise ApiError(409, "INVALID_STATE", "Tiket ini sudah memiliki jawaban AI/TEMPLATE.")

    body = require_non_empty_str(result.get("body"), "body", max_length=10000)
    kb_id = require_int(result.get("kb_id"), "kb_id", min_value=1)
    kb_row = conn.execute(
        """
        SELECT kb_id, service_id, is_active, answer_template
        FROM knowledge_base
        WHERE kb_id = ?
        """,
        (kb_id,),
    ).fetchone()
    if kb_row is None or not kb_row["is_active"] or kb_row["service_id"] != ticket["service_id"]:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Rujukan knowledge_base tidak aktif atau tidak sesuai layanan tiket.",
        )

    if kind == "TEMPLATE" and not (kb_row["answer_template"] or "").strip():
        raise ApiError(422, "VALIDATION_ERROR", "Template rujukan belum tersedia.")
    try:
        conn.execute(
            """
            INSERT INTO messages (
                ticket_id, sender_id, assignment_id, kb_id, source, body, created_at
            ) VALUES (?, NULL, ?, ?, ?, ?, ?)
            """,
            (ticket_id, assignment_id, kb_id, kind, body, now_iso),
        )
    except sqlite3.IntegrityError as exc:
        raise ApiError(
            409,
            "INVALID_STATE",
            "Jawaban AI atau TEMPLATE untuk tiket ini sudah pernah disimpan.",
        ) from exc

    return kb_id
