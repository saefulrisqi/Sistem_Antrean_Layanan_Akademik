"""Baca data penjadwalan yang konsisten untuk modul algoritma."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from backend.core.db import read_snapshot
from backend.tickets.support.validation import parse_json_value


def load_snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    """Muat snapshot read-only minimal untuk adapter Anggota 4."""
    with read_snapshot(conn):
        return _read_snapshot(conn)


def _read_snapshot(conn):
    waiting_rows = conn.execute("""
        SELECT
            t.ticket_id,
            t.ticket_number,
            t.service_id,
            s.category_id,
            t.program_code,
            t.initial_priority,
            t.current_priority,
            t.status,
            t.version,
            t.created_at,
            q.queue_entered_at,
            q.aging_started_at,
            q.entry_seq,
            q.estimated_wait
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        JOIN queues q ON q.ticket_id = t.ticket_id
        WHERE t.status = 'WAITING'
        ORDER BY q.queue_entered_at ASC, q.entry_seq ASC
        """).fetchall()

    agent_rows = conn.execute("""
        SELECT
            a.agent_id,
            a.code,
            a.home_priority,
            a.status,
            a.enabled,
            asg.assignment_id AS active_assignment_id,
            asg.ticket_id AS active_ticket_id,
            asg.started_at AS active_started_at,
            t.service_id AS active_service_id
        FROM ai_agents a
        LEFT JOIN assignments asg ON asg.agent_id = a.agent_id AND asg.ended_at IS NULL
        LEFT JOIN tickets t ON t.ticket_id = asg.ticket_id
        ORDER BY a.code ASC
        """).fetchall()

    officer_rows = conn.execute("""
        SELECT
            u.user_id AS officer_id,
            u.program_code,
            u.is_active,
            COALESCE(SUM(CASE WHEN asg.ended_at IS NULL AND asg.assignment_id IS NOT NULL THEN 1 ELSE 0 END), 0)
                AS open_assignments_count,
            MAX(asg.assigned_at) AS last_assigned_at
        FROM users u
        LEFT JOIN assignments asg ON asg.officer_id = u.user_id
        WHERE u.role_code = 'OFFICER' AND u.is_active = 1
        GROUP BY u.user_id, u.program_code, u.is_active
        ORDER BY u.user_id ASC
        """).fetchall()

    escalated_rows = conn.execute("""
        SELECT
            t.ticket_id,
            t.ticket_number,
            t.service_id,
            t.program_code,
            t.current_priority,
            t.status,
            t.version,
            t.created_at
        FROM tickets t
        LEFT JOIN assignments asg ON asg.ticket_id = t.ticket_id AND asg.ended_at IS NULL
        WHERE t.status = 'ESCALATED' AND asg.assignment_id IS NULL
        ORDER BY t.created_at ASC, t.ticket_id ASC
        """).fetchall()

    hours_rows = conn.execute("""
        SELECT schedule_id, weekday, specific_date, opens_at, closes_at, is_closed
        FROM operational_hours
        ORDER BY schedule_id ASC
        """).fetchall()

    settings = {
        row[0]: parse_json_value(row[1])
        for row in conn.execute("""SELECT setting_key,setting_value FROM settings
        WHERE setting_key IN ('timezone','ai_max_concurrency','estimate_sample_size')""")
    }
    sample_size = settings.get("estimate_sample_size", 10)
    service_rows = conn.execute(
        "SELECT service_id, spm_minutes, requires_officer, is_active FROM services"
    ).fetchall()

    service_durations: dict[int, dict[str, Any]] = {}
    for srow in service_rows:
        sid = srow["service_id"]
        recent_rows = conn.execute(
            """
            SELECT asg.started_at, asg.ended_at
            FROM assignments asg
            JOIN tickets t ON t.ticket_id = asg.ticket_id
            WHERE asg.agent_id IS NOT NULL
              AND asg.started_at IS NOT NULL
              AND asg.ended_at IS NOT NULL
              AND asg.outcome IN ('AI', 'TEMPLATE')
              AND t.service_id = ?
            ORDER BY asg.ended_at DESC, asg.assignment_id DESC
            LIMIT ?
            """,
            (sid, sample_size),
        ).fetchall()
        samples_minutes: list[float] = []
        for rrow in reversed(recent_rows):
            try:
                start_dt = datetime.fromisoformat(rrow["started_at"])
                end_dt = datetime.fromisoformat(rrow["ended_at"])
                delta_min = max(0.0, (end_dt - start_dt).total_seconds() / 60.0)
                samples_minutes.append(round(delta_min, 2))
            except ValueError:
                continue
        service_durations[sid] = {
            "spm_minutes": srow["spm_minutes"],
            "recent_ai_minutes": samples_minutes,
        }

    return {
        "waiting_tickets": [dict(r) for r in waiting_rows],
        "ai_agents": [
            {
                "agent_id": r["agent_id"],
                "code": r["code"],
                "home_priority": r["home_priority"],
                "status": r["status"],
                "enabled": bool(r["enabled"]),
                "active_assignment_id": r["active_assignment_id"],
                "active_ticket_id": r["active_ticket_id"],
                "active_started_at": r["active_started_at"],
                "active_service_id": r["active_service_id"],
            }
            for r in agent_rows
        ],
        "officers": [
            {
                "officer_id": r["officer_id"],
                "program_code": r["program_code"],
                "is_active": bool(r["is_active"]),
                "open_assignments_count": r["open_assignments_count"],
                "last_assigned_at": r["last_assigned_at"],
            }
            for r in officer_rows
        ],
        "escalated_tickets": [dict(r) for r in escalated_rows],
        "operational_hours": [
            {
                "schedule_id": r["schedule_id"],
                "weekday": r["weekday"],
                "specific_date": r["specific_date"],
                "opens_at": r["opens_at"],
                "closes_at": r["closes_at"],
                "is_closed": bool(r["is_closed"]),
            }
            for r in hours_rows
        ],
        "service_durations": service_durations,
        "settings": settings,
    }
