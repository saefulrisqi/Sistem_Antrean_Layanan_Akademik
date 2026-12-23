"""Daftar pengalihan untuk petugas serta pemantauan dan prioritas manual untuk admin."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from flask import g, jsonify, request

from backend.core.audit import log_event
from backend.core.auth import require_roles
from backend.core.db import WIB as JAKARTA_TZ
from backend.core.db import get_db, next_counter
from backend.core.errors import ApiError
from backend.core.integration import algorithm
from backend.tickets.processing.snapshot import load_snapshot
from backend.tickets.support.records import (
    check_version,
    create_notification,
    get_open_assignment,
    get_ticket_or_404,
    reset_wait,
)
from backend.tickets.support.responses import (
    build_redacted_officer_summary,
    build_ticket_dict,
)
from backend.tickets.support.validation import (
    VALID_PRIORITIES,
    get_page_param,
    now_jakarta,
    parse_json_value,
    require_non_empty_str,
)


@require_roles("OFFICER")
def officer_tickets():
    scope = (request.args.get("scope") or "all").strip().lower()
    if scope not in ("all", "mine", "escalated", "history"):
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Parameter scope harus all, mine, escalated, atau history.",
        )
    page, page_size, offset = get_page_param()

    db = get_db()
    user_id = g.user["user_id"]
    prodi = g.user["program_code"]

    if scope == "mine":
        where = "WHERE asg.officer_id = ?"
        params: list[Any] = [user_id]
    elif scope == "escalated":
        where = "WHERE t.program_code = ? AND t.status = 'ESCALATED'"
        params = [prodi]
    elif scope == "history":
        where = "WHERE t.program_code = ? AND t.status IN ('COMPLETED', 'CANCELLED')"
        params = [prodi]
    else:
        where = "WHERE asg.officer_id = ? OR (t.program_code = ? AND t.status IN ('ESCALATED', 'HUMAN_PROCESSING', 'COMPLETED', 'CANCELLED'))"
        params = [user_id, prodi]

    total = db.execute(
        f"""
        SELECT COUNT(*) AS cnt
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        LEFT JOIN assignments asg ON asg.ticket_id = t.ticket_id AND asg.ended_at IS NULL
        {where}
        """,
        params,
    ).fetchone()["cnt"]

    rows = db.execute(
        f"""
        SELECT
            t.ticket_id, t.ticket_number, s.category_id, t.service_id, t.program_code,
            t.initial_priority, t.current_priority, t.status, t.version,
            t.created_at, t.started_at, t.completed_at, asg.officer_id AS assigned_officer_id
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        LEFT JOIN assignments asg ON asg.ticket_id = t.ticket_id AND asg.ended_at IS NULL
        {where}
        ORDER BY t.created_at DESC, t.ticket_id DESC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        open_assignment = get_open_assignment(db, row["ticket_id"])
        if open_assignment is not None and open_assignment["officer_id"] == user_id:
            detail = build_ticket_dict(db, row["ticket_id"], viewer=g.user)
            detail["is_assigned_to_me"] = True
            items.append(detail)
        else:
            items.append(build_redacted_officer_summary(row))

    return jsonify({"items": items, "page": page, "total": total}), 200


@require_roles("ADMIN")
def admin_queue():
    db = get_db()
    snapshot = load_snapshot(db)
    aging_rows = db.execute("""
        SELECT log_id, actor_id, ticket_id, action, changes, created_at
        FROM activity_logs
        WHERE action IN ('QUEUE_AGING_PROMOTED', 'PRIORITY_CHANGED')
        ORDER BY created_at DESC, log_id DESC
        LIMIT 50
        """).fetchall()
    aging_events = [
        {
            "log_id": r["log_id"],
            "actor_id": r["actor_id"],
            "ticket_id": r["ticket_id"],
            "action": r["action"],
            "changes": parse_json_value(r["changes"], default={}),
            "created_at": r["created_at"],
        }
        for r in aging_rows
    ]

    adapter = algorithm()
    ordered_view = None
    algorithm_available = False
    if adapter is not None and hasattr(adapter, "describe_queue"):
        algorithm_available = True
        ordered_view = adapter.describe_queue(snapshot, datetime.now(JAKARTA_TZ))

    return (
        jsonify(
            {
                "algorithm_available": algorithm_available,
                "ordered_queue": ordered_view,
                "waiting_tickets": snapshot["waiting_tickets"],
                "ai_agents": snapshot["ai_agents"],
                "escalated_tickets": snapshot["escalated_tickets"],
                "aging_events": aging_events,
            }
        ),
        200,
    )


def priority(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] != "ADMIN":
        raise ApiError(
            403, "FORBIDDEN", "Hanya administrator yang dapat mengubah prioritas manual."
        )
    ticket = get_ticket_or_404(conn, ticket_id)
    version = check_version(ticket, payload)
    if ticket["status"] != "WAITING":
        raise ApiError(409, "INVALID_STATE", "Prioritas manual hanya dapat diubah saat WAITING.")
    new_priority = payload.get("current_priority")
    if not isinstance(new_priority, str) or new_priority not in VALID_PRIORITIES:
        raise ApiError(
            422, "VALIDATION_ERROR", "Nilai current_priority harus HIGH, MEDIUM, atau LOW."
        )
    if new_priority == ticket["current_priority"]:
        raise ApiError(
            422, "VALIDATION_ERROR", "Prioritas baru harus berbeda dari prioritas saat ini."
        )
    reason = require_non_empty_str(payload.get("reason"), "reason", max_length=500)

    now_iso = now_jakarta()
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
    reset_wait(conn, ticket_id, now_iso, new_entry_seq)
    create_notification(
        conn,
        user_id=ticket["user_id"],
        ticket_id=ticket_id,
        event_type="PRIORITY_CHANGED",
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=g.user["user_id"],
        ticket_id=ticket_id,
        action="PRIORITY_CHANGED",
        changes={
            "from_priority": ticket["current_priority"],
            "to_priority": new_priority,
            "reason": reason,
            "entry_seq": new_entry_seq,
            "from_version": version,
            "to_version": version + 1,
        },
    )
    return build_ticket_dict(conn, ticket_id, viewer=g.user)
