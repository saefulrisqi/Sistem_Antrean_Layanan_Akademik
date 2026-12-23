"""Terapkan hasil algoritma dan klaim satu pekerjaan untuk agen yang tersedia."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.core.audit import log_event
from backend.core.db import next_counter
from backend.core.errors import ApiError
from backend.tickets.support.records import (
    create_notification,
    get_open_assignment,
    require_transaction,
)
from backend.tickets.support.responses import build_ticket_dict
from backend.tickets.support.validation import (
    PRIORITY_RANK,
    VALID_PRIORITIES,
    now_jakarta,
    require_int,
    validate_iso_tz,
)


def apply_queue_update(
    conn: sqlite3.Connection,
    *,
    ticket_id: int,
    version: int,
    update: dict[str, Any],
) -> dict[str, Any]:
    """Simpan hasil aging/estimasi sah dari Anggota 4 untuk tiket WAITING."""
    require_transaction(conn)
    ticket_id = require_int(ticket_id, "ticket_id", min_value=1)
    version = require_int(version, "version", min_value=1)
    if not isinstance(update, dict):
        raise ApiError(422, "VALIDATION_ERROR", "Parameter update harus berupa dict.")

    for key in ("current_priority", "queue_entered_at", "aging_started_at", "estimated_wait"):
        if key not in update:
            raise ApiError(422, "VALIDATION_ERROR", f"Field update.{key} wajib ada.")

    new_priority = update["current_priority"]
    if not isinstance(new_priority, str) or new_priority not in VALID_PRIORITIES:
        raise ApiError(422, "VALIDATION_ERROR", "Prioritas tujuan tidak valid.")

    new_queue_entered_at = validate_iso_tz(update["queue_entered_at"], "update.queue_entered_at")
    new_aging_started_at = validate_iso_tz(update["aging_started_at"], "update.aging_started_at")
    raw_estimate = update["estimated_wait"]
    new_estimated_wait = (
        None
        if raw_estimate is None
        else require_int(raw_estimate, "update.estimated_wait", min_value=0)
    )

    ticket = conn.execute(
        """
        SELECT ticket_id, user_id, current_priority, status, version
        FROM tickets
        WHERE ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if ticket is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")
    if ticket["version"] != version:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah. Muat ulang data.")
    if ticket["status"] != "WAITING":
        raise ApiError(409, "INVALID_STATE", "Pembaruan antrean hanya berlaku untuk tiket WAITING.")

    queue_row = conn.execute(
        """
        SELECT ticket_id, queue_entered_at, aging_started_at, entry_seq, estimated_wait
        FROM queues
        WHERE ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if queue_row is None:
        raise ApiError(409, "INVALID_STATE", "Entri antrean tiket tidak ditemukan.")

    old_priority = ticket["current_priority"]
    if PRIORITY_RANK[new_priority] > PRIORITY_RANK[old_priority]:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Aging antrean tidak boleh menurunkan prioritas tiket.",
        )

    now_iso = now_jakarta()
    if new_priority != old_priority:
        new_entry_seq = next_counter(conn, "counter:queue_entry")
        cursor = conn.execute(
            """
            UPDATE tickets
            SET current_priority = ?, version = version + 1
            WHERE ticket_id = ? AND version = ? AND status = 'WAITING'
            """,
            (new_priority, ticket_id, version),
        )
        if cursor.rowcount != 1:
            raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")
        conn.execute(
            """
            UPDATE queues
            SET queue_entered_at = ?, aging_started_at = ?, entry_seq = ?, estimated_wait = ?
            WHERE ticket_id = ?
            """,
            (
                new_queue_entered_at,
                new_aging_started_at,
                new_entry_seq,
                new_estimated_wait,
                ticket_id,
            ),
        )
        create_notification(
            conn,
            user_id=ticket["user_id"],
            ticket_id=ticket_id,
            event_type="PRIORITY_PROMOTED",
            created_at=now_iso,
        )
        log_event(
            conn,
            actor_id=None,
            ticket_id=ticket_id,
            action="QUEUE_AGING_PROMOTED",
            changes={
                "from_priority": old_priority,
                "to_priority": new_priority,
                "queue_entered_at": new_queue_entered_at,
                "aging_started_at": new_aging_started_at,
                "entry_seq": new_entry_seq,
                "estimated_wait": new_estimated_wait,
                "from_version": version,
                "to_version": version + 1,
            },
        )
    else:
        timestamps_changed = (
            queue_row["queue_entered_at"] != new_queue_entered_at
            or queue_row["aging_started_at"] != new_aging_started_at
        )
        conn.execute(
            """
            UPDATE queues
            SET queue_entered_at = ?, aging_started_at = ?, estimated_wait = ?
            WHERE ticket_id = ?
            """,
            (new_queue_entered_at, new_aging_started_at, new_estimated_wait, ticket_id),
        )
        if timestamps_changed:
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
            log_event(
                conn,
                actor_id=None,
                ticket_id=ticket_id,
                action="QUEUE_UPDATED",
                changes={
                    "queue_entered_at": new_queue_entered_at,
                    "aging_started_at": new_aging_started_at,
                    "estimated_wait": new_estimated_wait,
                    "from_version": version,
                    "to_version": version + 1,
                },
            )

    return build_ticket_dict(conn, ticket_id)


def claim(
    conn: sqlite3.Connection,
    *,
    ticket_id: int,
    version: int,
    agent_id: int,
) -> dict[str, Any]:
    """Kunci penugasan AI secara atomik dan hapus entri antrean."""
    require_transaction(conn)
    ticket_id = require_int(ticket_id, "ticket_id", min_value=1)
    version = require_int(version, "version", min_value=1)
    agent_id = require_int(agent_id, "agent_id", min_value=1)

    ticket = conn.execute(
        """
        SELECT ticket_id, status, version, started_at
        FROM tickets
        WHERE ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if ticket is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")
    if ticket["version"] != version:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah. Muat ulang data.")
    if ticket["status"] != "WAITING":
        raise ApiError(409, "INVALID_STATE", "Hanya tiket WAITING yang dapat diambil AI.")

    if get_open_assignment(conn, ticket_id) is not None:
        raise ApiError(409, "ALREADY_ASSIGNED", "Tiket sudah memiliki penugasan aktif.")

    agent = conn.execute(
        """
        SELECT agent_id, code, status, enabled
        FROM ai_agents
        WHERE agent_id = ?
        """,
        (agent_id,),
    ).fetchone()
    if agent is None:
        raise ApiError(404, "NOT_FOUND", "Agen AI tidak ditemukan.")
    if not agent["enabled"] or agent["status"] != "AVAILABLE":
        raise ApiError(409, "INVALID_STATE", "Agen AI sedang tidak tersedia.")

    agent_open = conn.execute(
        "SELECT assignment_id FROM assignments WHERE agent_id = ? AND ended_at IS NULL LIMIT 1",
        (agent_id,),
    ).fetchone()
    if agent_open is not None:
        raise ApiError(409, "ALREADY_ASSIGNED", "Agen AI sudah memegang penugasan aktif.")

    now_iso = now_jakarta()
    try:
        cursor = conn.execute(
            """
            UPDATE tickets
            SET status = 'AI_PROCESSING',
                started_at = COALESCE(started_at, ?),
                version = version + 1
            WHERE ticket_id = ? AND version = ? AND status = 'WAITING'
            """,
            (now_iso, ticket_id, version),
        )
        if cursor.rowcount != 1:
            raise ApiError(409, "STALE_VERSION", "Tiket telah diubah proses lain.")

        del_cur = conn.execute("DELETE FROM queues WHERE ticket_id = ?", (ticket_id,))
        if del_cur.rowcount != 1:
            raise ApiError(409, "INVALID_STATE", "Entri antrean tiket tidak ditemukan.")

        agent_cur = conn.execute(
            """
            UPDATE ai_agents
            SET status = 'BUSY'
            WHERE agent_id = ? AND enabled = 1 AND status = 'AVAILABLE'
            """,
            (agent_id,),
        )
        if agent_cur.rowcount != 1:
            raise ApiError(409, "ALREADY_ASSIGNED", "Agen AI baru saja diambil proses lain.")

        insert_cursor = conn.execute(
            """
            INSERT INTO assignments (
                ticket_id, agent_id, officer_id, assigned_at, started_at, ended_at, outcome, reason
            ) VALUES (?, ?, NULL, ?, ?, NULL, NULL, NULL)
            """,
            (ticket_id, agent_id, now_iso, now_iso),
        )
        assignment_id = int(insert_cursor.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise ApiError(
            409,
            "ALREADY_ASSIGNED",
            "Tiket atau agen AI sudah diklaim oleh proses lain.",
        ) from exc

    log_event(
        conn,
        actor_id=None,
        ticket_id=ticket_id,
        action="AI_CLAIMED",
        changes={
            "assignment_id": assignment_id,
            "agent_id": agent_id,
            "agent_code": agent["code"],
            "from_status": "WAITING",
            "to_status": "AI_PROCESSING",
            "from_version": version,
            "to_version": version + 1,
        },
    )

    result = build_ticket_dict(conn, ticket_id)
    result["assignment_id"] = assignment_id
    return result
