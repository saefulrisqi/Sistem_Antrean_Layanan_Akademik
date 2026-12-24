"""Adapter snapshot backend QDEMIC. Seluruh perubahan persisten dilakukan oleh hooks."""

import compat  # noqa: F401  -- perbaikan impor penjadwal pada salinan kerja
from flask import has_app_context

from algorithms.aging import AgingManager
from algorithms.models import AIAgent, Officer, Ticket
from algorithms.moving_average import MovingAverageTracker
from algorithms.multi_server_scheduler import MultiServerScheduler
from algorithms.officer_assignment import OfficerAssigner
from algorithms.operating_calendar import OperatingCalendar
from algorithms.priority_queue import PriorityQueue
from algorithms.simulation import (
    SimulationError, compare_fifo_and_priority, create_default_calendar,
    create_default_scenario_tickets, specs_from_dicts,
)
from algorithms.wait_time_estimator import WaitTimeEstimator
from backend.core.db import get_db
from backend.core.errors import ApiError


def _calendar(rows):
    # SQLite memakai 1=Senin, datetime.weekday() memakai 0=Senin.
    return OperatingCalendar.from_operational_hours_records(
        dict(row, weekday=None if row["weekday"] is None else row["weekday"] - 1,
             is_closed=bool(row["is_closed"]))
        for row in rows
    )


def is_open(now):
    """Kontrak backend hanya meneruskan waktu, baca jadwal dalam transaksi klaim."""
    if not has_app_context():
        return create_default_calendar().is_open(now)
    rows = get_db().execute("SELECT * FROM operational_hours")
    return _calendar(rows).is_open(now)


def _ticket(row):
    # Snapshot sengaja tidak memuat identitas pemohon dan isi pertanyaan.
    # Nilai pengisi hanya dipakai di memori dan tidak disalin ke respons.
    return Ticket.from_dict({
        "user_id": "private", "description": "private", "category_id": "private",
        "initial_priority": row["current_priority"], **row,
    })


def _agent(row):
    return AIAgent(
        code=row["code"], home_priority=row["home_priority"], agent_id=row["agent_id"],
        status=row["status"], enabled=row["enabled"],
        current_ticket_id=row.get("active_ticket_id"),
        current_assignment_id=row.get("active_assignment_id"),
        current_service_id=row.get("active_service_id"), busy_since=row.get("active_started_at"),
    )


class _Aging(AgingManager):
    def next_promotion_time(self, ticket):
        # Jadwal yang hanya berisi pengecualian tanggal bisa berakhir sebelum 180 menit.
        try:
            return super().next_promotion_time(ticket)
        except ValueError:
            if self.calendar.weekly_schedule():
                raise
            return None


def _state(snapshot, now):
    calendar = _calendar(snapshot["operational_hours"])
    scheduler = MultiServerScheduler(
        calendar, _Aging(calendar, threshold_minutes=180),
        agents=[_agent(a) for a in snapshot["ai_agents"]],
        max_concurrency=snapshot["settings"].get("ai_max_concurrency", 1),
    )
    queue = PriorityQueue(_ticket(t) for t in snapshot["waiting_tickets"])
    scheduler.aging_manager.refresh(queue, now)
    return scheduler, queue


def _estimates(snapshot, now, scheduler, queue):
    tracker = MovingAverageTracker(window_size=snapshot["settings"].get("estimate_sample_size", 10))
    for sid, data in snapshot["service_durations"].items():
        tracker.register_service(sid, data["spm_minutes"])
        for minutes in data["recent_ai_minutes"]:
            if minutes > 0:  # respons instan dapat dibulatkan menjadi nol
                tracker.record_duration(sid, minutes)
    return WaitTimeEstimator(scheduler, tracker).estimate_all(queue, now, refresh_aging=False)


def describe_queue(snapshot, now):
    """Urutan efektif tanpa menulis database. Versi tetap mengikuti snapshot."""
    scheduler, queue = _state(snapshot, now)
    waits = _estimates(snapshot, now, scheduler, queue)
    original = {row["ticket_id"]: row for row in snapshot["waiting_tickets"]}
    result = []
    for position, ticket in enumerate(queue.to_ordered_list(), 1):
        row = dict(original[ticket.ticket_id], position=position, estimated_wait=waits[ticket.ticket_id])
        if ticket.current_priority != row["current_priority"]:
            row.update(current_priority=ticket.current_priority.value, entry_seq=ticket.entry_seq,
                       queue_entered_at=ticket.queue_entered_at.isoformat(),
                       aging_started_at=ticket.aging_started_at.isoformat())
        result.append(row)
    return result


def preview(snapshot, now):
    """Proyeksi apabila seluruh tiket tetap menunggu. Tidak memanggil hook tulis."""
    if not snapshot["waiting_tickets"]:
        return []
    queue = PriorityQueue(_ticket(t) for t in snapshot["waiting_tickets"])
    calendar = _calendar(snapshot["operational_hours"])
    aging = _Aging(calendar, threshold_minutes=180)
    stages = []
    for minutes in (0, 180, 360):
        try:
            at = calendar.add_working_minutes(now, minutes) if minutes else now
        except ValueError:
            break  # Kalender tidak memiliki cukup menit kerja di masa depan.
        aging.refresh(queue, at)
        ordered = queue.to_ordered_list()
        root = ordered[0].current_priority
        stages.append({
            "minutes": minutes,
            "at": at.isoformat(),
            "heap_priority": root.value,
            "heap": [t.ticket_number for t in queue.heap_array(root)],
            "ordered": [{"id": t.ticket_number, "entered": t.queue_entered_at.isoformat(),
                         "init": t.initial_priority.value, "curr": t.current_priority.value}
                        for t in ordered],
        })
    return stages


def queue_updates(snapshot, now):
    keys = ("current_priority", "queue_entered_at", "aging_started_at", "estimated_wait")
    original = {row["ticket_id"]: row for row in snapshot["waiting_tickets"]}
    updates = []
    for row in describe_queue(snapshot, now):
        tid = row["ticket_id"]
        if any(row[k] != original[tid][k] for k in keys):
            updates.append({"ticket_id": tid, "version": row["version"],
                            "update": {k: row[k] for k in keys}})
    return updates


def select_next(snapshot, now):
    scheduler, queue = _state(snapshot, now)
    choices = scheduler.select_next(queue, now, refresh_aging=False, max_slots=1)
    if not choices:
        return None
    picked = choices[0]
    # Gunakan versi persisten, bukan versi sementara setelah simulasi aging.
    row = next(r for r in snapshot["waiting_tickets"] if r["ticket_id"] == picked.ticket_id)
    return {"ticket_id": picked.ticket_id, "version": row["version"],
            "agent_id": scheduler.get_agent(picked.agent_code).agent_id}


def choose_officer(snapshot, ticket_id):
    row = next((r for r in snapshot["escalated_tickets"] if r["ticket_id"] == ticket_id), None)
    if row is None:
        return None
    officers = [
        Officer(user_id=o["officer_id"], program_code=o["program_code"], is_active=o["is_active"],
                open_assignment_count=o["open_assignments_count"], last_assigned_at=o["last_assigned_at"])
        for o in snapshot["officers"] if o["program_code"] == row["program_code"]
    ]
    selected = OfficerAssigner(officers).select_officer(_ticket(row))
    return selected.user_id if selected else None


def simulate(payload):
    """Perbandingan terisolasi pada kalender demo dan agen standar tim."""
    try:
        if set(payload) - {"tickets", "max_concurrency", "enable_aging"}:
            raise ValueError("Gunakan tickets, max_concurrency atau enable_aging.")
        limit = payload.get("max_concurrency", 1)
        if type(limit) is not int or not 1 <= limit <= 7:
            raise ValueError("max_concurrency harus 1–7.")
        if type(payload.get("enable_aging", True)) is not bool:
            raise ValueError("enable_aging harus berupa boolean.")
        if "tickets" in payload:
            rows = payload["tickets"]
            if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
                raise ValueError("Masukkan 1–500 tiket simulasi.")
            tickets = specs_from_dicts(rows)
        else:
            tickets = create_default_scenario_tickets()
        return compare_fifo_and_priority(
            tickets, max_concurrency=limit, enable_aging=payload.get("enable_aging", True),
        ).to_dict()
    except (ValueError, TypeError, OverflowError, SimulationError) as exc:
        raise ApiError(422, "VALIDATION_ERROR", str(exc)) from exc
