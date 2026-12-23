"""Satu putaran penjadwalan tiket. Pemanggil mengatur kapan putaran berjalan."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from backend.core.db import WIB as JAKARTA_TZ
from backend.core.db import get_db, write_tx
from backend.core.errors import ApiError
from backend.tickets import hooks
from backend.tickets.processing.payload import build_ai_payload
from backend.tickets.processing.snapshot import load_snapshot
from backend.tickets.support.validation import parse_json_value as parse_json_value


def _safe_finish_ai(assignment_id, result):
    # Jangan kaitkan hasil dari tugas lain dengan tiket yang sedang diproses.
    if not isinstance(result, dict) or result.get("assignment_id", assignment_id) != assignment_id:
        result = {"kind": "ESCALATE", "reason": "INVALID_AI_RESULT"}
    if result.get("kind") == "ESCALATE" and not re.fullmatch(
        r"[A-Z][A-Z0-9_]{0,63}", str(result.get("reason", ""))
    ):
        result = {"kind": "ESCALATE", "reason": "INVALID_AI_RESULT"}
    try:
        with write_tx() as conn:
            return hooks.finish_ai(conn, assignment_id=assignment_id, result=result)
    except ApiError as exc:
        if exc.status != 422:
            raise
    with write_tx() as conn:
        return hooks.finish_ai(
            conn,
            assignment_id=assignment_id,
            result={"kind": "ESCALATE", "reason": "INVALID_AI_RESULT"},
        )


def offer_officer(ticket_id, algorithm):
    """Baca beban petugas terbaru sebelum menawarkan tiket dalam transaksi yang sama."""
    with write_tx() as conn:
        snapshot = load_snapshot(conn)
        ticket = next(
            (t for t in snapshot["escalated_tickets"] if t["ticket_id"] == ticket_id), None
        )
        if ticket is None:
            return None
        snapshot["officers"] = [
            o for o in snapshot["officers"] if o["program_code"] == ticket["program_code"]
        ]
        candidates = {o["officer_id"] for o in snapshot["officers"]}
        if not candidates:
            return None
        version = ticket["version"]
        officer_id = algorithm.choose_officer(snapshot, ticket_id)
        if type(officer_id) is not int or officer_id not in candidates:
            return None
        assigned = hooks.assign_officer(
            conn, ticket_id=ticket_id, version=version, officer_id=officer_id
        )
        return {"ticket_id": ticket_id, "officer_id": assigned["assigned_officer"]}


def _claim_available(algorithm, now):
    with write_tx() as conn:
        snapshot = load_snapshot(conn)
        busy = sum(a["active_assignment_id"] is not None for a in snapshot["ai_agents"])
        if (
            busy >= snapshot["settings"].get("ai_max_concurrency", 1)
            or algorithm.is_open(now) is not True
        ):
            return None
        selection = algorithm.select_next(snapshot, now)
        if (
            not isinstance(selection, dict)
            or not {"ticket_id", "version", "agent_id"} <= selection.keys()
        ):
            return None
        claimed = hooks.claim(
            conn,
            ticket_id=selection["ticket_id"],
            version=selection["version"],
            agent_id=selection["agent_id"],
        )
        payload = build_ai_payload(
            conn, ticket_id=claimed["ticket_id"], assignment_id=claimed["assignment_id"]
        )
        return claimed["ticket_id"], payload


def _answer(payload, responder):
    if payload["requires_officer"]:
        return {"kind": "ESCALATE", "reason": "OFFICIAL_ACTION_REQUIRED"}
    if not payload["knowledge_base"]:
        return {"kind": "ESCALATE", "reason": "NO_ACTIVE_REFERENCE"}
    if not payload["question"]:
        return {"kind": "ESCALATE", "reason": "UNSAFE_INPUT"}
    try:
        return responder.answer(payload)
    except Exception:
        return {"kind": "ESCALATE", "reason": "AI_RESPONDER_ERROR"}


def run_once(*, now: datetime | None = None, algorithm: Any = None, responder: Any = None):
    """Jalankan satu putaran pembaruan antrean, pemrosesan AI dan penawaran ke petugas."""
    now = now or datetime.now(JAKARTA_TZ)
    now = now.astimezone(JAKARTA_TZ) if now.tzinfo else now.replace(tzinfo=JAKARTA_TZ)
    summary = {
        "queue_updates_applied": 0,
        "claimed_ticket_id": None,
        "assignment_id": None,
        "ai_outcome": None,
        "officer_assignments": [],
    }
    if algorithm is None:
        return summary
    _refresh_queue(algorithm, now, summary)
    _process_one_ticket(algorithm, responder, now, summary)
    _offer_waiting_cases(algorithm, summary)
    return summary


def _refresh_queue(algorithm, now, summary):
    """Satu perubahan yang kedaluwarsa tidak menghentikan pembaruan tiket lain."""
    if callable(getattr(algorithm, "queue_updates", None)):
        updates = algorithm.queue_updates(load_snapshot(get_db()), now) or []
        for item in updates:
            if not isinstance(item, dict) or not {"ticket_id", "version", "update"} <= item.keys():
                continue
            try:
                with write_tx() as conn:
                    hooks.apply_queue_update(
                        conn,
                        ticket_id=item["ticket_id"],
                        version=item["version"],
                        update=item["update"],
                    )
                summary["queue_updates_applied"] += 1
            except ApiError as exc:
                if exc.status not in (404, 409, 422):
                    raise


def _process_one_ticket(algorithm, responder, now, summary):
    """Klaim hanya jika pemilih tiket dan penjawab siap."""
    if callable(getattr(responder, "answer", None)) and all(
        callable(getattr(algorithm, m, None)) for m in ("is_open", "select_next")
    ):
        try:
            work = _claim_available(algorithm, now)
        except ApiError as exc:
            if exc.status not in (404, 409, 422):
                raise
            work = None
        if work:
            ticket_id, payload = work
            assignment_id = payload["assignment_id"]
            summary.update(claimed_ticket_id=ticket_id, assignment_id=assignment_id)
            # Lepaskan kunci tulis SQLite sebelum menunggu jawaban AI.
            result = _answer(payload, responder)
            try:
                summary["ai_outcome"] = _safe_finish_ai(assignment_id, result)["status"]
            except ApiError as exc:
                if exc.status != 409:
                    raise
                summary["ai_outcome"] = "STALE_RESULT"


def _offer_waiting_cases(algorithm, summary):
    if callable(getattr(algorithm, "choose_officer", None)):
        for ticket in load_snapshot(get_db())["escalated_tickets"]:
            offered = offer_officer(ticket["ticket_id"], algorithm)
            if offered:
                summary["officer_assignments"].append(offered)
