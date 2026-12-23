"""Mesin simulasi event-driven perbandingan FIFO vs Priority Queue QDEMIC.

Menjalankan kedua disiplin antrean pada masukan tiket, kalender operasional,
konfigurasi agen AI, dan batas konkurensi yang identik menggunakan
``BinaryMinHeap`` internal sebagai antrean peristiwa (tanpa ``heapq``).
Keluaran metrik kompatibel langsung dengan ``algorithms.visualization``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Final

from algorithms.aging import AgingManager, DEFAULT_AGING_THRESHOLD_MINUTES
from algorithms.binary_heap import BinaryMinHeap
from algorithms.enums import (
    AIStatus,
    PRIORITY_EXECUTION_ORDER,
    Priority,
    TicketStatus,
)
from algorithms.linked_queue import LinkedQueue
from algorithms.models import (
    AIAgent,
    Assignment,
    EMPTY,
    Identifier,
    Officer,
    PromotionEvent,
    ServiceConfig,
    Ticket,
    WIB,
    ensure_aware_datetime,
    format_iso_datetime,
    validate_bool,
    validate_identifier,
    validate_int,
    validate_non_empty_str,
    validate_positive_number,
)
from algorithms.moving_average import DEFAULT_WINDOW_SIZE, MovingAverageTracker
from algorithms.multi_server_scheduler import (
    MultiServerScheduler,
    VALID_AI_OUTCOMES,
    create_default_agents,
)
from algorithms.officer_assignment import OfficerAssigner
from algorithms.operating_calendar import OperatingCalendar, TimeInterval
from algorithms.priority_queue import PriorityQueue
from algorithms.visualization import (
    capture_operation_diff,
    serialize_aging_events,
    serialize_comparison,
    serialize_dispatch_proposals,
    serialize_linked_queue,
    serialize_priority_queue,
)
from algorithms.wait_time_estimator import WaitTimeEstimator

MODE_FIFO: Final[str] = "FIFO"
MODE_PRIORITY_QUEUE: Final[str] = "PRIORITY_QUEUE"

_EVENT_FINISH: Final[int] = 0
_EVENT_ARRIVAL: Final[int] = 1
_EVENT_PROMOTE: Final[int] = 2
_EVENT_OFFICER_FINISH: Final[int] = 3
_EVENT_OPEN: Final[int] = 4


class SimulationError(RuntimeError):
    """Exception domain simulasi dengan kode selaras kontrak API."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code: str = validate_non_empty_str(code, "code")
        self.message: str = validate_non_empty_str(message, "message")

    def to_dict(self) -> dict[str, dict[str, str]]:
        """Mengonversi error ke format JSON kontrak API QDEMIC."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
            }
        }


def _minutes_to_timedelta(minutes: float) -> timedelta:
    """Mengonversi durasi menit positif ke ``timedelta`` minimal 1 mikrodetik."""
    duration = timedelta(minutes=minutes)
    if duration <= timedelta(0):
        return timedelta(microseconds=1)
    return duration


def _minutes_between(start: datetime, end: datetime) -> float:
    """Menghitung selisih menit non-negatif di antara dua timestamp aware."""
    elapsed = (end - start).total_seconds() / 60.0
    return max(0.0, elapsed)


def _mean_or_none(values: list[float]) -> float | None:
    """Mengembalikan rata-rata 4 desimal atau ``None`` jika daftar kosong."""
    if not values:
        return None
    return round(sum(values) / len(values), 4)


def _max_or_none(values: list[float]) -> float | None:
    """Mengembalikan nilai maksimum 4 desimal atau ``None`` jika daftar kosong."""
    if not values:
        return None
    return round(max(values), 4)


def _min_or_none(values: list[float]) -> float | None:
    """Mengembalikan nilai minimum 4 desimal atau ``None`` jika daftar kosong."""
    if not values:
        return None
    return round(min(values), 4)


@dataclass(frozen=True)
class SimulationTicketSpec:
    """Spesifikasi satu tiket masukan untuk skenario simulasi yang identik."""

    ticket_id: Identifier
    ticket_number: str
    priority: Priority
    arrival_time: datetime
    service_duration_minutes: float
    service_id: Identifier = 1
    category_id: Identifier = 1
    user_id: Identifier = "sim-user"
    description: str = "Tiket simulasi QDEMIC"
    program_code: str | None = None
    outcome: str = "AI"
    human_duration_minutes: float | None = None
    is_failure: bool = False

    def __post_init__(self) -> None:
        tid = validate_identifier(self.ticket_id, "ticket_id")
        tnum = validate_non_empty_str(self.ticket_number, "ticket_number")
        prio = Priority.from_value(self.priority)
        arrival = ensure_aware_datetime(self.arrival_time, "arrival_time", to_wib=True)
        duration = float(
            validate_positive_number(
                self.service_duration_minutes, "service_duration_minutes"
            )
        )
        sid = validate_identifier(self.service_id, "service_id")
        cid = validate_identifier(self.category_id, "category_id")
        uid = validate_identifier(self.user_id, "user_id")
        desc = validate_non_empty_str(self.description, "description")
        prog = (
            None
            if self.program_code is None
            else validate_non_empty_str(self.program_code, "program_code")
        )
        outcome_code = validate_non_empty_str(self.outcome, "outcome")
        if outcome_code not in VALID_AI_OUTCOMES:
            allowed = ", ".join(sorted(VALID_AI_OUTCOMES))
            raise ValueError(
                f"Nilai outcome tidak valid: {outcome_code!r}. Pilihan sah: {allowed}."
            )
        human_dur = (
            None
            if self.human_duration_minutes is None
            else float(
                validate_positive_number(
                    self.human_duration_minutes, "human_duration_minutes"
                )
            )
        )
        failure_flag = validate_bool(self.is_failure, "is_failure")

        object.__setattr__(self, "ticket_id", tid)
        object.__setattr__(self, "ticket_number", tnum)
        object.__setattr__(self, "priority", prio)
        object.__setattr__(self, "arrival_time", arrival)
        object.__setattr__(self, "service_duration_minutes", duration)
        object.__setattr__(self, "service_id", sid)
        object.__setattr__(self, "category_id", cid)
        object.__setattr__(self, "user_id", uid)
        object.__setattr__(self, "description", desc)
        object.__setattr__(self, "program_code", prog)
        object.__setattr__(self, "outcome", outcome_code)
        object.__setattr__(self, "human_duration_minutes", human_dur)
        object.__setattr__(self, "is_failure", failure_flag)

    def to_ticket(self, calendar_tz: Any = WIB) -> Ticket:
        """Membuat instance ``Ticket`` baru berstatus ``WAITING`` pada waktu tiba."""
        arrival_local = self.arrival_time.astimezone(calendar_tz)
        return Ticket(
            ticket_id=self.ticket_id,
            ticket_number=self.ticket_number,
            user_id=self.user_id,
            category_id=self.category_id,
            service_id=self.service_id,
            description=self.description,
            initial_priority=self.priority,
            current_priority=self.priority,
            status=TicketStatus.WAITING,
            created_at=arrival_local,
            queue_entered_at=arrival_local,
            aging_started_at=arrival_local,
            program_code=self.program_code,
        )

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi spesifikasi tiket simulasi ke dictionary JSON-serializable."""
        return {
            "ticket_id": self.ticket_id,
            "ticket_number": self.ticket_number,
            "priority": self.priority.value,
            "arrival_time": format_iso_datetime(self.arrival_time, to_wib=True),
            "service_duration_minutes": self.service_duration_minutes,
            "service_id": self.service_id,
            "category_id": self.category_id,
            "user_id": self.user_id,
            "description": self.description,
            "program_code": self.program_code,
            "outcome": self.outcome,
            "human_duration_minutes": self.human_duration_minutes,
            "is_failure": self.is_failure,
        }


@dataclass(frozen=True)
class TicketSimulationRecord:
    """Hasil eksekusi satu tiket di dalam sebuah simulasi."""

    ticket_id: Identifier
    ticket_number: str
    service_id: Identifier
    initial_priority: Priority
    final_priority: Priority
    arrival_time: datetime
    start_time: datetime
    end_time: datetime
    wait_minutes: float
    working_wait_minutes: float
    service_duration_minutes: float
    turnaround_minutes: float
    agent_code: str
    is_cross_priority_help: bool
    was_promoted: bool
    promotion_count: int
    estimated_wait_at_arrival: int | None
    outcome: str
    final_status: str
    officer_id: Identifier | None = None
    officer_wait_minutes: float | None = None
    officer_completed_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi catatan satu tiket ke dictionary JSON-serializable."""
        return {
            "ticket_id": self.ticket_id,
            "ticket_number": self.ticket_number,
            "service_id": self.service_id,
            "initial_priority": self.initial_priority.value,
            "final_priority": self.final_priority.value,
            "arrival_time": format_iso_datetime(self.arrival_time, to_wib=True),
            "start_time": format_iso_datetime(self.start_time, to_wib=True),
            "end_time": format_iso_datetime(self.end_time, to_wib=True),
            "wait_minutes": round(self.wait_minutes, 4),
            "working_wait_minutes": round(self.working_wait_minutes, 4),
            "service_duration_minutes": round(self.service_duration_minutes, 4),
            "turnaround_minutes": round(self.turnaround_minutes, 4),
            "agent_code": self.agent_code,
            "is_cross_priority_help": self.is_cross_priority_help,
            "was_promoted": self.was_promoted,
            "promotion_count": self.promotion_count,
            "estimated_wait_at_arrival": self.estimated_wait_at_arrival,
            "outcome": self.outcome,
            "final_status": self.final_status,
            "officer_id": self.officer_id,
            "officer_wait_minutes": (
                None
                if self.officer_wait_minutes is None
                else round(self.officer_wait_minutes, 4)
            ),
            "officer_completed_at": (
                None
                if self.officer_completed_at is None
                else format_iso_datetime(self.officer_completed_at, to_wib=True)
            ),
        }


@dataclass(frozen=True)
class SimulationResult:
    """Ringkasan hasil lengkap satu eksekusi simulasi (FIFO atau Priority Queue)."""

    mode: str
    scenario_name: str
    records: tuple[TicketSimulationRecord, ...]
    service_order: tuple[str, ...]
    promotions: tuple[PromotionEvent, ...]
    total_tickets: int
    average_wait_minutes: float | None
    average_working_wait_minutes: float | None
    max_wait_minutes: float | None
    min_wait_minutes: float | None
    average_turnaround_minutes: float | None
    average_wait_by_priority: dict[str, float | None]
    average_working_wait_by_priority: dict[str, float | None]
    max_wait_by_priority: dict[str, float | None]
    total_span_minutes: float
    throughput_per_hour: float | None
    agent_utilization: dict[str, dict[str, Any]]
    average_estimate_mae_minutes: float | None
    trace: tuple[dict[str, Any], ...] = ()
    officer_summary: dict[str, Any] | None = None
    is_provisional: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi hasil ke dict yang kompatibel dengan ``serialize_comparison``."""
        return {
            "mode": self.mode,
            "scenario_name": self.scenario_name,
            "is_provisional": self.is_provisional,
            "total_tickets": self.total_tickets,
            "service_order": list(self.service_order),
            "promotions_count": len(self.promotions),
            "promotions": serialize_aging_events(self.promotions),
            "average_wait_minutes": self.average_wait_minutes,
            "average_working_wait_minutes": self.average_working_wait_minutes,
            "max_wait_minutes": self.max_wait_minutes,
            "min_wait_minutes": self.min_wait_minutes,
            "average_turnaround_minutes": self.average_turnaround_minutes,
            "average_wait_by_priority": dict(self.average_wait_by_priority),
            "average_working_wait_by_priority": dict(
                self.average_working_wait_by_priority
            ),
            "max_wait_by_priority": dict(self.max_wait_by_priority),
            "total_span_minutes": round(self.total_span_minutes, 4),
            "throughput_per_hour": self.throughput_per_hour,
            "average_estimate_mae_minutes": self.average_estimate_mae_minutes,
            "agent_utilization": {
                code: dict(stats) for code, stats in self.agent_utilization.items()
            },
            "officer_summary": (
                None if self.officer_summary is None else dict(self.officer_summary)
            ),
            "records": [record.to_dict() for record in self.records],
            "trace": list(self.trace),
        }


@dataclass(frozen=True)
class ComparisonResult:
    """Hasil perbandingan berdampingan antara FIFO dan Priority Queue."""

    scenario_name: str
    fifo: SimulationResult
    priority_queue: SimulationResult
    comparison_payload: dict[str, Any]
    is_provisional: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Mengembalikan payload siap JSON untuk grafik dan tabel perbandingan."""
        return dict(self.comparison_payload)


@dataclass(frozen=True)
class _SimEvent:
    """Satu peristiwa kronologis pada heap event simulasi."""

    event_id: int
    event_time: datetime
    kind: int
    tie_order: int
    ticket_id: Identifier | None = None
    assignment_id: Identifier | None = None
    agent_code: str | None = None
    spec_index: int | None = None
    expected_version: int | None = None

    @property
    def sort_key(self) -> tuple[datetime, int, int, int]:
        return (self.event_time, self.kind, self.tie_order, self.event_id)


def _sim_event_key(event: _SimEvent) -> tuple[datetime, int, int, int]:
    return event.sort_key


def _sim_event_id(event: _SimEvent) -> int:
    return event.event_id


def _validate_specs(
    tickets: Iterable[SimulationTicketSpec],
) -> list[SimulationTicketSpec]:
    """Memvalidasi daftar tiket simulasi dan mengurutkannya berdasarkan waktu tiba."""
    if isinstance(tickets, (str, bytes)):
        raise ValueError("Parameter tickets tidak boleh berupa string atau bytes.")

    validated: list[SimulationTicketSpec] = []
    seen_ids: set[tuple[bool, Identifier]] = set()
    seen_numbers: set[str] = set()

    for item in tickets:
        if not isinstance(item, SimulationTicketSpec):
            raise TypeError(
                "Setiap elemen tickets harus berupa SimulationTicketSpec, "
                f"bukan {type(item).__name__}."
            )
        id_key = (isinstance(item.ticket_id, str), item.ticket_id)
        if id_key in seen_ids:
            raise ValueError(
                f"Duplikasi ticket_id pada skenario simulasi: {item.ticket_id!r}."
            )
        if item.ticket_number in seen_numbers:
            raise ValueError(
                "Duplikasi ticket_number pada skenario simulasi: "
                f"{item.ticket_number!r}."
            )
        seen_ids.add(id_key)
        seen_numbers.add(item.ticket_number)
        validated.append(item)

    indexed = list(enumerate(validated))
    indexed.sort(key=lambda pair: (pair[1].arrival_time, pair[0]))
    return [pair[1] for pair in indexed]


def _prepare_agents(agents: Iterable[AIAgent] | None) -> list[AIAgent]:
    """Menyiapkan salinan daftar agen AI yang bersih untuk satu sesi simulasi."""
    raw = create_default_agents() if agents is None else list(agents)
    if isinstance(agents, (str, bytes)):
        raise ValueError("Parameter agents tidak boleh berupa string atau bytes.")

    seen_codes: set[str] = set()
    prepared: list[AIAgent] = []
    for agent in raw:
        if not isinstance(agent, AIAgent):
            raise TypeError(
                f"Setiap elemen agents harus berupa AIAgent, bukan {type(agent).__name__}."
            )
        if agent.code in seen_codes:
            raise ValueError(f"Duplikasi kode agen AI: {agent.code!r}.")
        seen_codes.add(agent.code)
        if agent.status is AIStatus.BUSY or agent.current_ticket_id is not None:
            raise ValueError(
                f"Agen simulasi {agent.code!r} harus dalam kondisi tidak sibuk "
                "saat awal simulasi."
            )
        prepared.append(agent.copy())
    return prepared


def _prepare_officer_assigner(
    officers: Iterable[Officer] | None,
    *,
    strict_program_match: bool,
    calendar_tz: Any,
) -> OfficerAssigner | None:
    """Menyiapkan salinan ``OfficerAssigner`` jika daftar petugas disertakan."""
    if officers is None:
        return None
    if isinstance(officers, (str, bytes)):
        raise ValueError("Parameter officers tidak boleh berupa string atau bytes.")
    cloned = [officer.copy() for officer in officers]
    return OfficerAssigner(
        cloned,
        strict_program_match=strict_program_match,
        tz=calendar_tz,
    )


def _check_servability(
    *,
    specs: list[SimulationTicketSpec],
    agents: list[AIAgent],
    max_concurrency: int | None,
    calendar: OperatingCalendar,
    allow_cross_priority_help: bool,
    enable_aging: bool,
) -> None:
    """Memastikan seluruh tiket memiliki agen dan jadwal buka yang mampu melayani."""
    if not specs:
        return
    if max_concurrency == 0:
        raise SimulationError(
            "NO_CAPACITY",
            "Batas max_concurrency bernilai 0 sehingga tidak ada tiket yang dapat diproses.",
        )

    capable = [
        agent
        for agent in agents
        if agent.enabled and agent.status is AIStatus.AVAILABLE
    ]
    if not capable:
        raise SimulationError(
            "NO_CAPACITY",
            "Tidak ada agen AI aktif (enabled & AVAILABLE) untuk menjalankan simulasi.",
        )

    earliest_date = min(spec.arrival_time.astimezone(calendar.tz).date() for spec in specs)
    if not calendar.has_open_schedule(earliest_date):
        raise SimulationError(
            "CALENDAR_CLOSED",
            f"Kalender operasional tidak memiliki jadwal buka sejak {earliest_date.isoformat()}.",
        )

    if allow_cross_priority_help:
        return

    home_priorities = {agent.home_priority for agent in capable}
    for spec in specs:
        cursor = spec.priority
        if cursor in home_priorities:
            continue
        reachable = False
        if enable_aging:
            while cursor.can_promote:
                cursor = cursor.promoted
                if cursor in home_priorities:
                    reachable = True
                    break
        if not reachable:
            raise SimulationError(
                "UNSERVABLE_QUEUE",
                f"Tiket {spec.ticket_number!r} ({spec.priority.value}) tidak memiliki "
                "agen utama aktif dan bantuan lintas tingkat dinonaktifkan.",
            )


def _build_tracker(
    duration_tracker: MovingAverageTracker | None,
    service_configs: Iterable[ServiceConfig] | None,
    window_size: int,
) -> MovingAverageTracker:
    """Membuat salinan ``MovingAverageTracker`` terisolasi untuk satu simulasi."""
    if duration_tracker is not None:
        if not isinstance(duration_tracker, MovingAverageTracker):
            raise TypeError(
                "duration_tracker harus berupa instance MovingAverageTracker atau None, "
                f"bukan {type(duration_tracker).__name__}."
            )
        tracker = duration_tracker.copy()
    else:
        tracker = MovingAverageTracker(window_size=window_size)

    if service_configs is not None:
        for cfg in service_configs:
            tracker.register_service_config(cfg)
    return tracker


def _compute_simulation_result(
    *,
    mode: str,
    scenario_name: str,
    records: list[TicketSimulationRecord],
    service_order: list[str],
    promotions: list[PromotionEvent],
    agent_utilization: dict[str, dict[str, Any]],
    calendar: OperatingCalendar,
    trace: list[dict[str, Any]],
    officer_assigner: OfficerAssigner | None,
    is_provisional: bool,
) -> SimulationResult:
    """Menghitung seluruh metrik agregat satu eksekusi simulasi."""
    ordered_records = sorted(
        records,
        key=lambda rec: (rec.start_time, rec.arrival_time, rec.ticket_number),
    )

    waits = [rec.wait_minutes for rec in ordered_records]
    working_waits = [rec.working_wait_minutes for rec in ordered_records]
    turnarounds = [rec.turnaround_minutes for rec in ordered_records]

    avg_wait_by_prio: dict[str, float | None] = {}
    avg_work_by_prio: dict[str, float | None] = {}
    max_wait_by_prio: dict[str, float | None] = {}
    for level in PRIORITY_EXECUTION_ORDER:
        subset = [rec for rec in ordered_records if rec.initial_priority is level]
        avg_wait_by_prio[level.value] = _mean_or_none([r.wait_minutes for r in subset])
        avg_work_by_prio[level.value] = _mean_or_none(
            [r.working_wait_minutes for r in subset]
        )
        max_wait_by_prio[level.value] = _max_or_none([r.wait_minutes for r in subset])

    estimate_errors = [
        abs(rec.wait_minutes - float(rec.estimated_wait_at_arrival))
        for rec in ordered_records
        if rec.estimated_wait_at_arrival is not None
    ]

    if ordered_records:
        earliest_arrival = min(rec.arrival_time for rec in ordered_records)
        latest_end = max(rec.end_time for rec in ordered_records)
        total_span = _minutes_between(earliest_arrival, latest_end)
        operating_span = calendar.working_minutes(earliest_arrival, latest_end)
        if operating_span > 0:
            throughput: float | None = round(
                len(ordered_records) / (operating_span / 60.0), 4
            )
        elif total_span > 0:
            throughput = round(len(ordered_records) / (total_span / 60.0), 4)
        else:
            throughput = None
    else:
        total_span = 0.0
        throughput = None

    rounded_util: dict[str, dict[str, Any]] = {
        code: {
            "home_priority": stats["home_priority"],
            "tasks_completed": stats["tasks_completed"],
            "busy_minutes": round(stats["busy_minutes"], 4),
            "cross_priority_helps": stats["cross_priority_helps"],
        }
        for code in sorted(agent_utilization)
        for stats in (agent_utilization[code],)
    }

    officer_summary = (
        None if officer_assigner is None else officer_assigner.get_workload_summary()
    )

    return SimulationResult(
        mode=mode,
        scenario_name=scenario_name,
        records=tuple(ordered_records),
        service_order=tuple(service_order),
        promotions=tuple(promotions),
        total_tickets=len(ordered_records),
        average_wait_minutes=_mean_or_none(waits),
        average_working_wait_minutes=_mean_or_none(working_waits),
        max_wait_minutes=_max_or_none(waits),
        min_wait_minutes=_min_or_none(waits),
        average_turnaround_minutes=_mean_or_none(turnarounds),
        average_wait_by_priority=avg_wait_by_prio,
        average_working_wait_by_priority=avg_work_by_prio,
        max_wait_by_priority=max_wait_by_prio,
        total_span_minutes=round(total_span, 4),
        throughput_per_hour=throughput,
        agent_utilization=rounded_util,
        average_estimate_mae_minutes=_mean_or_none(estimate_errors),
        trace=tuple(trace),
        officer_summary=officer_summary,
        is_provisional=is_provisional,
    )


def _try_start_human_task(
    *,
    officer_assigner: OfficerAssigner | None,
    escalated_ticket: Ticket,
    spec: SimulationTicketSpec,
    end_time: datetime,
    default_human_duration_minutes: float | None,
    active_human: dict[Identifier, tuple[Ticket, Identifier, datetime, int]],
    record_idx: int,
    event_heap: BinaryMinHeap[_SimEvent],
    next_event_id: int,
) -> int:
    """Mencoba menugaskan tiket ``ESCALATED`` ke petugas manusia jika dikonfigurasi."""
    if officer_assigner is None:
        return next_event_id

    human_dur = (
        spec.human_duration_minutes
        if spec.human_duration_minutes is not None
        else default_human_duration_minutes
    )
    if human_dur is None:
        return next_event_id

    offered, assignment = officer_assigner.assign_officer(escalated_ticket, end_time)
    if assignment is None or assignment.officer_id is None:
        return next_event_id

    accepted_ticket, _ = officer_assigner.accept_assignment(
        offered, assignment.officer_id, end_time
    )
    human_end = end_time + _minutes_to_timedelta(human_dur)
    active_human[accepted_ticket.ticket_id] = (
        accepted_ticket,
        assignment.officer_id,
        end_time,
        record_idx,
    )
    event_heap.insert(
        _SimEvent(
            event_id=next_event_id,
            event_time=human_end,
            kind=_EVENT_OFFICER_FINISH,
            tie_order=0,
            ticket_id=accepted_ticket.ticket_id,
        )
    )
    return next_event_id + 1


def _finalize_human_task(
    *,
    ticket_id: Identifier,
    sim_time: datetime,
    officer_assigner: OfficerAssigner,
    active_human: dict[Identifier, tuple[Ticket, Identifier, datetime, int]],
    records: list[TicketSimulationRecord],
) -> None:
    """Menyelesaikan tugas petugas manusia dan memperbarui catatan tiket."""
    entry = active_human.pop(ticket_id, None)
    if entry is None:
        return
    human_ticket, officer_id, human_start, rec_idx = entry
    done_ticket, _ = officer_assigner.complete_assignment(
        human_ticket,
        officer_id,
        sim_time,
        summary="Diselesaikan dalam simulasi QDEMIC.",
    )
    rec = records[rec_idx]
    records[rec_idx] = TicketSimulationRecord(
        ticket_id=rec.ticket_id,
        ticket_number=rec.ticket_number,
        service_id=rec.service_id,
        initial_priority=rec.initial_priority,
        final_priority=rec.final_priority,
        arrival_time=rec.arrival_time,
        start_time=rec.start_time,
        end_time=rec.end_time,
        wait_minutes=rec.wait_minutes,
        working_wait_minutes=rec.working_wait_minutes,
        service_duration_minutes=rec.service_duration_minutes,
        turnaround_minutes=rec.turnaround_minutes,
        agent_code=rec.agent_code,
        is_cross_priority_help=rec.is_cross_priority_help,
        was_promoted=rec.was_promoted,
        promotion_count=rec.promotion_count,
        estimated_wait_at_arrival=rec.estimated_wait_at_arrival,
        outcome=rec.outcome,
        final_status=done_ticket.status.value,
        officer_id=officer_id,
        officer_wait_minutes=_minutes_between(rec.end_time, human_start),
        officer_completed_at=sim_time,
    )


def _schedule_next_open_if_needed(
    *,
    calendar: OperatingCalendar,
    sim_time: datetime,
    scheduled_open_at: datetime | None,
    has_waiting: bool,
    event_heap: BinaryMinHeap[_SimEvent],
    next_event_id: int,
) -> tuple[datetime | None, int]:
    """Menjadwalkan event buka berikutnya jika ada tiket menunggu saat layanan tutup."""
    if not has_waiting or calendar.is_open(sim_time) or scheduled_open_at is not None:
        return scheduled_open_at, next_event_id

    if not calendar.has_open_schedule(sim_time.date()):
        raise SimulationError(
            "CALENDAR_CLOSED",
            f"Tidak ada jadwal buka setelah {sim_time.isoformat()} untuk melayani sisa antrean.",
        )
    try:
        open_time = calendar.next_open_time(sim_time)
    except ValueError as exc:
        raise SimulationError("CALENDAR_CLOSED", str(exc)) from exc

    if open_time > sim_time:
        event_heap.insert(
            _SimEvent(
                event_id=next_event_id,
                event_time=open_time,
                kind=_EVENT_OPEN,
                tie_order=0,
            )
        )
        return open_time, next_event_id + 1
    return scheduled_open_at, next_event_id


def create_default_calendar(
    *,
    holidays: Iterable[date] | None = None,
) -> OperatingCalendar:
    """Membuat kalender operasional standar Senin–Jumat 08:00–16:00 WIB."""
    weekly = {day: [TimeInterval(time(8, 0), time(16, 0))] for day in range(5)}
    return OperatingCalendar(weekly, holidays=holidays, tz=WIB)


def specs_from_dicts(
    items: Iterable[Mapping[str, Any]],
) -> list[SimulationTicketSpec]:
    """Mengonversi daftar dictionary (mis. payload JSON API) menjadi spesifikasi simulasi."""
    if isinstance(items, (str, bytes)):
        raise ValueError("Parameter items tidak boleh berupa string atau bytes.")

    specs: list[SimulationTicketSpec] = []
    for idx, row in enumerate(items, start=1):
        if not isinstance(row, Mapping):
            raise TypeError(
                f"Elemen ke-{idx} harus berupa Mapping, bukan {type(row).__name__}."
            )
        duration = row.get("service_duration_minutes", row.get("duration_minutes"))
        if duration is None:
            raise ValueError(
                f"Elemen ke-{idx} wajib memiliki service_duration_minutes atau duration_minutes."
            )
        priority = row.get("priority", row.get("initial_priority"))
        if priority is None:
            raise ValueError(
                f"Elemen ke-{idx} wajib memiliki priority atau initial_priority."
            )
        arrival = row.get("arrival_time")
        if arrival is None:
            raise ValueError(f"Elemen ke-{idx} wajib memiliki arrival_time.")

        specs.append(
            SimulationTicketSpec(
                ticket_id=row.get("ticket_id", idx),
                ticket_number=row.get("ticket_number", f"SIM-{idx:03d}"),
                priority=priority,
                arrival_time=arrival,
                service_duration_minutes=duration,
                service_id=row.get("service_id", 1),
                category_id=row.get("category_id", 1),
                user_id=row.get("user_id", "sim-user"),
                description=row.get("description", "Tiket simulasi QDEMIC"),
                program_code=row.get("program_code"),
                outcome=row.get("outcome", "AI"),
                human_duration_minutes=row.get("human_duration_minutes"),
                is_failure=bool(row.get("is_failure", False)),
            )
        )
    return specs


def create_default_scenario_tickets(
    *,
    base_time: datetime | str | None = None,
) -> list[SimulationTicketSpec]:
    """Membuat skenario demo bawaan 8 tiket lintas prioritas untuk perbandingan."""
    start = (
        datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
        if base_time is None
        else ensure_aware_datetime(base_time, "base_time", to_wib=True)
    )
    return [
        SimulationTicketSpec(1, "C001", Priority.LOW, start, 12.0, service_id=31),
        SimulationTicketSpec(
            2, "C002", Priority.LOW, start + timedelta(minutes=1), 10.0, service_id=31
        ),
        SimulationTicketSpec(
            3, "B001", Priority.MEDIUM, start + timedelta(minutes=2), 8.0, service_id=21
        ),
        SimulationTicketSpec(
            4, "C003", Priority.LOW, start + timedelta(minutes=3), 9.0, service_id=31
        ),
        SimulationTicketSpec(
            5, "A001", Priority.HIGH, start + timedelta(minutes=4), 6.0, service_id=11
        ),
        SimulationTicketSpec(
            6, "B002", Priority.MEDIUM, start + timedelta(minutes=5), 7.0, service_id=21
        ),
        SimulationTicketSpec(
            7, "A002", Priority.HIGH, start + timedelta(minutes=6), 5.0, service_id=11
        ),
        SimulationTicketSpec(
            8, "C004", Priority.LOW, start + timedelta(minutes=7), 11.0, service_id=31
        ),
    ]


def run_fifo_simulation(
    tickets: Iterable[SimulationTicketSpec],
    *,
    calendar: OperatingCalendar | None = None,
    agents: Iterable[AIAgent] | None = None,
    max_concurrency: int | None = None,
    officers: Iterable[Officer] | None = None,
    strict_program_match: bool = True,
    default_human_duration_minutes: float | None = None,
    scenario_name: str = "Simulasi FIFO",
    record_trace: bool = False,
    max_trace_steps: int | None = None,
    is_provisional: bool = False,
) -> SimulationResult:
    """Menjalankan simulasi disiplin FIFO murni memakai ``LinkedQueue``.

    Menggunakan kalender operasional, agen AI, sifat non-preemptive, dan batas
    ``max_concurrency`` yang identik dengan ``run_priority_simulation``.
    """
    specs = _validate_specs(tickets)
    resolved_calendar = create_default_calendar() if calendar is None else calendar
    if not isinstance(resolved_calendar, OperatingCalendar):
        raise TypeError(
            "calendar harus berupa OperatingCalendar atau None, "
            f"bukan {type(resolved_calendar).__name__}."
        )
    if max_concurrency is not None:
        validate_int(max_concurrency, "max_concurrency", min_value=0)
    validate_bool(record_trace, "record_trace")
    validate_bool(is_provisional, "is_provisional")
    validate_bool(strict_program_match, "strict_program_match")
    if max_trace_steps is not None:
        validate_int(max_trace_steps, "max_trace_steps", min_value=1)
    if default_human_duration_minutes is not None:
        default_human_duration_minutes = float(
            validate_positive_number(
                default_human_duration_minutes, "default_human_duration_minutes"
            )
        )
    title = validate_non_empty_str(scenario_name, "scenario_name")

    sim_agents_list = _prepare_agents(agents)
    _check_servability(
        specs=specs,
        agents=sim_agents_list,
        max_concurrency=max_concurrency,
        calendar=resolved_calendar,
        allow_cross_priority_help=True,
        enable_aging=False,
    )

    officer_assigner = _prepare_officer_assigner(
        officers,
        strict_program_match=strict_program_match,
        calendar_tz=resolved_calendar.tz,
    )

    agent_map: dict[str, AIAgent] = {agent.code: agent for agent in sim_agents_list}
    util_stats: dict[str, dict[str, Any]] = {
        agent.code: {
            "home_priority": agent.home_priority.value,
            "tasks_completed": 0,
            "busy_minutes": 0.0,
            "cross_priority_helps": 0,
        }
        for agent in sim_agents_list
    }

    fifo_queue: LinkedQueue[tuple[Ticket, SimulationTicketSpec]] = LinkedQueue()
    event_heap: BinaryMinHeap[_SimEvent] = BinaryMinHeap(
        key_func=_sim_event_key,
        id_func=_sim_event_id,
    )
    next_event_id = 1
    for idx, spec in enumerate(specs):
        event_heap.insert(
            _SimEvent(
                event_id=next_event_id,
                event_time=spec.arrival_time.astimezone(resolved_calendar.tz),
                kind=_EVENT_ARRIVAL,
                tie_order=idx,
                spec_index=idx,
            )
        )
        next_event_id += 1

    active_ai: dict[
        str, tuple[Ticket, SimulationTicketSpec, datetime, datetime]
    ] = {}
    active_human: dict[Identifier, tuple[Ticket, Identifier, datetime, int]] = {}
    records: list[TicketSimulationRecord] = []
    service_order: list[str] = []
    trace: list[dict[str, Any]] = []
    scheduled_open_at: datetime | None = None

    while not event_heap.is_empty():
        peeked = event_heap.peek()
        if peeked is EMPTY:
            break
        sim_time = peeked.event_time

        while not event_heap.is_empty():
            curr = event_heap.peek()
            if curr is EMPTY or curr.event_time != sim_time:
                break
            event = event_heap.extract_min()
            if event is EMPTY:
                break

            if event.kind == _EVENT_FINISH and event.agent_code is not None:
                entry = active_ai.pop(event.agent_code, None)
                if entry is None:
                    continue
                ticket, spec, start_time, arrival_local = entry
                agent = agent_map[event.agent_code]
                agent_map[event.agent_code] = agent.copy(
                    status=AIStatus.AVAILABLE if agent.enabled else AIStatus.INACTIVE,
                    current_ticket_id=None,
                    current_service_id=None,
                    busy_since=None,
                )
                util_stats[event.agent_code]["tasks_completed"] += 1
                util_stats[event.agent_code]["busy_minutes"] += (
                    spec.service_duration_minutes
                )

                new_status = (
                    TicketStatus.ESCALATED
                    if spec.outcome == "ESCALATE"
                    else TicketStatus.AI_RESPONDED
                )
                finished_ticket = ticket.copy(
                    status=new_status,
                    assigned_agent=None,
                    version=ticket.version + 1,
                )
                rec = TicketSimulationRecord(
                    ticket_id=ticket.ticket_id,
                    ticket_number=ticket.ticket_number,
                    service_id=ticket.service_id,
                    initial_priority=spec.priority,
                    final_priority=ticket.current_priority,
                    arrival_time=arrival_local,
                    start_time=start_time,
                    end_time=sim_time,
                    wait_minutes=_minutes_between(arrival_local, start_time),
                    working_wait_minutes=resolved_calendar.working_minutes(
                        arrival_local, start_time
                    ),
                    service_duration_minutes=spec.service_duration_minutes,
                    turnaround_minutes=_minutes_between(arrival_local, sim_time),
                    agent_code=event.agent_code,
                    is_cross_priority_help=False,
                    was_promoted=False,
                    promotion_count=0,
                    estimated_wait_at_arrival=None,
                    outcome=spec.outcome,
                    final_status=finished_ticket.status.value,
                )
                rec_idx = len(records)
                records.append(rec)

                if spec.outcome == "ESCALATE":
                    next_event_id = _try_start_human_task(
                        officer_assigner=officer_assigner,
                        escalated_ticket=finished_ticket,
                        spec=spec,
                        end_time=sim_time,
                        default_human_duration_minutes=default_human_duration_minutes,
                        active_human=active_human,
                        record_idx=rec_idx,
                        event_heap=event_heap,
                        next_event_id=next_event_id,
                    )

            elif event.kind == _EVENT_ARRIVAL and event.spec_index is not None:
                spec = specs[event.spec_index]
                ticket = spec.to_ticket(resolved_calendar.tz)
                fifo_queue.enqueue((ticket, spec))

            elif event.kind == _EVENT_OFFICER_FINISH and event.ticket_id is not None:
                if officer_assigner is not None:
                    _finalize_human_task(
                        ticket_id=event.ticket_id,
                        sim_time=sim_time,
                        officer_assigner=officer_assigner,
                        active_human=active_human,
                        records=records,
                    )

            elif event.kind == _EVENT_OPEN:
                scheduled_open_at = None

        if resolved_calendar.is_open(sim_time):
            while not fifo_queue.is_empty():
                if max_concurrency is not None and len(active_ai) >= max_concurrency:
                    break
                available_codes = sorted(
                    code
                    for code, agent in agent_map.items()
                    if agent.is_available_for_dispatch
                )
                if not available_codes:
                    break

                should_trace = record_trace and (
                    max_trace_steps is None or len(trace) < max_trace_steps
                )
                before_snap = (
                    serialize_linked_queue(
                        fifo_queue,
                        item_serializer=lambda pair: pair[0].to_dict(
                            include_internal=True
                        ),
                    )
                    if should_trace
                    else None
                )

                pair = fifo_queue.dequeue()
                if pair is EMPTY:
                    break
                ticket, spec = pair
                chosen_code = available_codes[0]
                chosen_agent = agent_map[chosen_code]

                running_ticket = ticket.copy(
                    status=TicketStatus.AI_PROCESSING,
                    assigned_agent=chosen_code,
                    started_at=sim_time,
                    version=ticket.version + 1,
                )
                agent_map[chosen_code] = chosen_agent.copy(
                    status=AIStatus.BUSY,
                    current_ticket_id=ticket.ticket_id,
                    current_service_id=ticket.service_id,
                    busy_since=sim_time,
                )
                active_ai[chosen_code] = (
                    running_ticket,
                    spec,
                    sim_time,
                    spec.arrival_time.astimezone(resolved_calendar.tz),
                )
                service_order.append(ticket.ticket_number)

                finish_time = sim_time + _minutes_to_timedelta(
                    spec.service_duration_minutes
                )
                event_heap.insert(
                    _SimEvent(
                        event_id=next_event_id,
                        event_time=finish_time,
                        kind=_EVENT_FINISH,
                        tie_order=0,
                        agent_code=chosen_code,
                        ticket_id=ticket.ticket_id,
                    )
                )
                next_event_id += 1

                if should_trace and before_snap is not None:
                    after_snap = serialize_linked_queue(
                        fifo_queue,
                        item_serializer=lambda pair: pair[0].to_dict(
                            include_internal=True
                        ),
                    )
                    trace.append(
                        capture_operation_diff(
                            before_snap,
                            after_snap,
                            operation="fifo_dispatch",
                            selected_id=ticket.ticket_id,
                            reason=f"Tiket terdepan FIFO {ticket.ticket_number} -> agen {chosen_code}.",
                            metadata={
                                "timestamp": format_iso_datetime(sim_time, to_wib=True),
                                "agent_code": chosen_code,
                            },
                        )
                    )
        else:
            scheduled_open_at, next_event_id = _schedule_next_open_if_needed(
                calendar=resolved_calendar,
                sim_time=sim_time,
                scheduled_open_at=scheduled_open_at,
                has_waiting=not fifo_queue.is_empty(),
                event_heap=event_heap,
                next_event_id=next_event_id,
            )

    return _compute_simulation_result(
        mode=MODE_FIFO,
        scenario_name=title,
        records=records,
        service_order=service_order,
        promotions=[],
        agent_utilization=util_stats,
        calendar=resolved_calendar,
        trace=trace,
        officer_assigner=officer_assigner,
        is_provisional=is_provisional,
    )


def run_priority_simulation(
    tickets: Iterable[SimulationTicketSpec],
    *,
    calendar: OperatingCalendar | None = None,
    agents: Iterable[AIAgent] | None = None,
    max_concurrency: int | None = None,
    enable_aging: bool = True,
    aging_threshold_minutes: int | float = DEFAULT_AGING_THRESHOLD_MINUTES,
    allow_cross_priority_help: bool = True,
    duration_tracker: MovingAverageTracker | None = None,
    service_configs: Iterable[ServiceConfig] | None = None,
    window_size: int = DEFAULT_WINDOW_SIZE,
    record_estimates: bool = False,
    officers: Iterable[Officer] | None = None,
    strict_program_match: bool = True,
    default_human_duration_minutes: float | None = None,
    scenario_name: str = "Simulasi Priority Queue",
    record_trace: bool = False,
    max_trace_steps: int | None = None,
    is_provisional: bool = False,
) -> SimulationResult:
    """Menjalankan simulasi Priority Queue tiga-heap dengan Aging dan Multi-Server.

    Menggunakan ``PriorityQueue``, ``AgingManager``, ``MultiServerScheduler``,
    ``MovingAverageTracker``, dan opsional ``WaitTimeEstimator`` serta
    ``OfficerAssigner`` secara penuh.
    """
    specs = _validate_specs(tickets)
    resolved_calendar = create_default_calendar() if calendar is None else calendar
    if not isinstance(resolved_calendar, OperatingCalendar):
        raise TypeError(
            "calendar harus berupa OperatingCalendar atau None, "
            f"bukan {type(resolved_calendar).__name__}."
        )
    if max_concurrency is not None:
        validate_int(max_concurrency, "max_concurrency", min_value=0)
    validate_bool(enable_aging, "enable_aging")
    validate_bool(allow_cross_priority_help, "allow_cross_priority_help")
    validate_bool(record_estimates, "record_estimates")
    validate_bool(record_trace, "record_trace")
    validate_bool(is_provisional, "is_provisional")
    validate_bool(strict_program_match, "strict_program_match")
    validate_positive_number(aging_threshold_minutes, "aging_threshold_minutes")
    validate_int(window_size, "window_size", min_value=1)
    if max_trace_steps is not None:
        validate_int(max_trace_steps, "max_trace_steps", min_value=1)
    if default_human_duration_minutes is not None:
        default_human_duration_minutes = float(
            validate_positive_number(
                default_human_duration_minutes, "default_human_duration_minutes"
            )
        )
    title = validate_non_empty_str(scenario_name, "scenario_name")

    sim_agents_list = _prepare_agents(agents)
    _check_servability(
        specs=specs,
        agents=sim_agents_list,
        max_concurrency=max_concurrency,
        calendar=resolved_calendar,
        allow_cross_priority_help=allow_cross_priority_help,
        enable_aging=enable_aging,
    )

    aging_manager = AgingManager(
        resolved_calendar,
        threshold_minutes=aging_threshold_minutes,
    )
    scheduler = MultiServerScheduler(
        resolved_calendar,
        aging_manager,
        agents=sim_agents_list,
        max_concurrency=max_concurrency,
    )
    tracker = _build_tracker(duration_tracker, service_configs, window_size)
    estimator = (
        WaitTimeEstimator(scheduler, tracker) if record_estimates else None
    )
    officer_assigner = _prepare_officer_assigner(
        officers,
        strict_program_match=strict_program_match,
        calendar_tz=resolved_calendar.tz,
    )

    queue = PriorityQueue()
    event_heap: BinaryMinHeap[_SimEvent] = BinaryMinHeap(
        key_func=_sim_event_key,
        id_func=_sim_event_id,
    )
    next_event_id = 1
    for idx, spec in enumerate(specs):
        event_heap.insert(
            _SimEvent(
                event_id=next_event_id,
                event_time=spec.arrival_time.astimezone(resolved_calendar.tz),
                kind=_EVENT_ARRIVAL,
                tie_order=idx,
                spec_index=idx,
            )
        )
        next_event_id += 1

    util_stats: dict[str, dict[str, Any]] = {
        agent.code: {
            "home_priority": agent.home_priority.value,
            "tasks_completed": 0,
            "busy_minutes": 0.0,
            "cross_priority_helps": 0,
        }
        for agent in sim_agents_list
    }
    spec_by_id: dict[Identifier, SimulationTicketSpec] = {
        spec.ticket_id: spec for spec in specs
    }
    estimate_at_arrival: dict[Identifier, int | None] = {}
    promotion_counts: dict[Identifier, int] = {spec.ticket_id: 0 for spec in specs}
    active_ai: dict[
        Identifier,
        tuple[Ticket, Assignment, SimulationTicketSpec, datetime, datetime, bool],
    ] = {}
    active_human: dict[Identifier, tuple[Ticket, Identifier, datetime, int]] = {}
    records: list[TicketSimulationRecord] = []
    service_order: list[str] = []
    trace: list[dict[str, Any]] = []
    scheduled_open_at: datetime | None = None

    def _schedule_promotion_for(ticket: Ticket, now_local: datetime) -> None:
        nonlocal next_event_id
        if not enable_aging or not ticket.current_priority.can_promote:
            return
        promote_at = aging_manager.next_promotion_time(ticket)
        if promote_at is not None and promote_at > now_local:
            event_heap.insert(
                _SimEvent(
                    event_id=next_event_id,
                    event_time=promote_at,
                    kind=_EVENT_PROMOTE,
                    tie_order=ticket.entry_seq or 0,
                    ticket_id=ticket.ticket_id,
                    expected_version=ticket.version,
                )
            )
            next_event_id += 1

    while not event_heap.is_empty():
        peeked = event_heap.peek()
        if peeked is EMPTY:
            break
        sim_time = peeked.event_time
        pending_aging_refresh = False

        while not event_heap.is_empty():
            curr = event_heap.peek()
            if curr is EMPTY or curr.event_time != sim_time:
                break
            event = event_heap.extract_min()
            if event is EMPTY:
                break

            if event.kind == _EVENT_FINISH and event.assignment_id is not None:
                entry = active_ai.pop(event.assignment_id, None)
                if entry is None:
                    continue
                claimed, assignment, spec, start_time, arrival_local, is_help = entry
                finished_ticket, closed_assignment = scheduler.finish_ai(
                    assignment.assignment_id,
                    claimed,
                    spec.outcome,
                    sim_time,
                )
                tracker.record_duration(
                    spec.service_id,
                    spec.service_duration_minutes,
                    is_failure=spec.is_failure,
                )

                agent_code = closed_assignment.agent_code or ""
                if agent_code in util_stats:
                    util_stats[agent_code]["tasks_completed"] += 1
                    util_stats[agent_code]["busy_minutes"] += (
                        spec.service_duration_minutes
                    )
                    if is_help:
                        util_stats[agent_code]["cross_priority_helps"] += 1

                promo_count = promotion_counts.get(spec.ticket_id, 0)
                rec = TicketSimulationRecord(
                    ticket_id=finished_ticket.ticket_id,
                    ticket_number=finished_ticket.ticket_number,
                    service_id=finished_ticket.service_id,
                    initial_priority=spec.priority,
                    final_priority=finished_ticket.current_priority,
                    arrival_time=arrival_local,
                    start_time=start_time,
                    end_time=sim_time,
                    wait_minutes=_minutes_between(arrival_local, start_time),
                    working_wait_minutes=resolved_calendar.working_minutes(
                        arrival_local, start_time
                    ),
                    service_duration_minutes=spec.service_duration_minutes,
                    turnaround_minutes=_minutes_between(arrival_local, sim_time),
                    agent_code=agent_code,
                    is_cross_priority_help=is_help,
                    was_promoted=promo_count > 0,
                    promotion_count=promo_count,
                    estimated_wait_at_arrival=estimate_at_arrival.get(spec.ticket_id),
                    outcome=spec.outcome,
                    final_status=finished_ticket.status.value,
                )
                rec_idx = len(records)
                records.append(rec)

                if spec.outcome == "ESCALATE":
                    next_event_id = _try_start_human_task(
                        officer_assigner=officer_assigner,
                        escalated_ticket=finished_ticket,
                        spec=spec,
                        end_time=sim_time,
                        default_human_duration_minutes=default_human_duration_minutes,
                        active_human=active_human,
                        record_idx=rec_idx,
                        event_heap=event_heap,
                        next_event_id=next_event_id,
                    )

            elif event.kind == _EVENT_ARRIVAL and event.spec_index is not None:
                spec = specs[event.spec_index]
                ticket = spec.to_ticket(resolved_calendar.tz)
                inserted = queue.insert(ticket)
                if estimator is not None:
                    estimate_at_arrival[inserted.ticket_id] = estimator.estimate_wait(
                        queue,
                        inserted.ticket_id,
                        sim_time,
                        allow_cross_priority_help=allow_cross_priority_help,
                        refresh_aging=enable_aging,
                    )
                _schedule_promotion_for(inserted, sim_time)

            elif event.kind == _EVENT_PROMOTE and event.ticket_id is not None:
                if enable_aging:
                    current = queue.search_ticket(event.ticket_id)
                    if (
                        current is not None
                        and current.version == event.expected_version
                    ):
                        pending_aging_refresh = True

            elif event.kind == _EVENT_OFFICER_FINISH and event.ticket_id is not None:
                if officer_assigner is not None:
                    _finalize_human_task(
                        ticket_id=event.ticket_id,
                        sim_time=sim_time,
                        officer_assigner=officer_assigner,
                        active_human=active_human,
                        records=records,
                    )

            elif event.kind == _EVENT_OPEN:
                scheduled_open_at = None

        if pending_aging_refresh and enable_aging and not queue.is_empty():
            should_trace = record_trace and (
                max_trace_steps is None or len(trace) < max_trace_steps
            )
            before_aging = serialize_priority_queue(queue) if should_trace else None
            applied = aging_manager.refresh(queue, sim_time)
            for promo in applied:
                promotion_counts[promo.ticket_id] = (
                    promotion_counts.get(promo.ticket_id, 0) + 1
                )
                promoted_ticket = queue.search_ticket(promo.ticket_id)
                if promoted_ticket is not None:
                    _schedule_promotion_for(promoted_ticket, sim_time)
            if should_trace and before_aging is not None and applied:
                trace.append(
                    capture_operation_diff(
                        before_aging,
                        serialize_priority_queue(queue),
                        operation="aging_promote",
                        selected_id=applied[0].ticket_id,
                        reason=f"{len(applied)} tiket naik prioritas melalui Aging.",
                        metadata={
                            "timestamp": format_iso_datetime(sim_time, to_wib=True),
                            "promotions": serialize_aging_events(applied),
                        },
                    )
                )

        if resolved_calendar.is_open(sim_time) and not queue.is_empty():
            proposals = scheduler.select_next(
                queue,
                sim_time,
                refresh_aging=False,
                allow_cross_priority_help=allow_cross_priority_help,
            )
            if proposals:
                should_trace = record_trace and (
                    max_trace_steps is None or len(trace) < max_trace_steps
                )
                before_dispatch = (
                    serialize_priority_queue(queue) if should_trace else None
                )
                for proposal in proposals:
                    claimed, assignment = scheduler.claim(
                        queue,
                        proposal.ticket_id,
                        proposal.agent_code,
                        sim_time,
                        expected_version=proposal.ticket_version,
                        require_open=True,
                        refresh_aging=False,
                    )
                    spec = spec_by_id[claimed.ticket_id]
                    active_ai[assignment.assignment_id] = (
                        claimed,
                        assignment,
                        spec,
                        sim_time,
                        spec.arrival_time.astimezone(resolved_calendar.tz),
                        proposal.is_cross_priority_help,
                    )
                    service_order.append(claimed.ticket_number)

                    finish_time = sim_time + _minutes_to_timedelta(
                        spec.service_duration_minutes
                    )
                    event_heap.insert(
                        _SimEvent(
                            event_id=next_event_id,
                            event_time=finish_time,
                            kind=_EVENT_FINISH,
                            tie_order=0,
                            assignment_id=assignment.assignment_id,
                            agent_code=proposal.agent_code,
                            ticket_id=claimed.ticket_id,
                        )
                    )
                    next_event_id += 1

                if should_trace and before_dispatch is not None:
                    trace.append(
                        capture_operation_diff(
                            before_dispatch,
                            serialize_priority_queue(queue),
                            operation="priority_dispatch",
                            selected_id=proposals[0].ticket_id,
                            reason=proposals[0].reason,
                            metadata={
                                "timestamp": format_iso_datetime(sim_time, to_wib=True),
                                "dispatch": serialize_dispatch_proposals(proposals),
                            },
                        )
                    )
        else:
            scheduled_open_at, next_event_id = _schedule_next_open_if_needed(
                calendar=resolved_calendar,
                sim_time=sim_time,
                scheduled_open_at=scheduled_open_at,
                has_waiting=not queue.is_empty(),
                event_heap=event_heap,
                next_event_id=next_event_id,
            )

    return _compute_simulation_result(
        mode=MODE_PRIORITY_QUEUE,
        scenario_name=title,
        records=records,
        service_order=service_order,
        promotions=aging_manager.history(),
        agent_utilization=util_stats,
        calendar=resolved_calendar,
        trace=trace,
        officer_assigner=officer_assigner,
        is_provisional=is_provisional,
    )


def compare_fifo_and_priority(
    tickets: Iterable[SimulationTicketSpec],
    *,
    calendar: OperatingCalendar | None = None,
    agents: Iterable[AIAgent] | None = None,
    max_concurrency: int | None = None,
    enable_aging: bool = True,
    aging_threshold_minutes: int | float = DEFAULT_AGING_THRESHOLD_MINUTES,
    allow_cross_priority_help: bool = True,
    duration_tracker: MovingAverageTracker | None = None,
    service_configs: Iterable[ServiceConfig] | None = None,
    window_size: int = DEFAULT_WINDOW_SIZE,
    record_estimates: bool = False,
    officers: Iterable[Officer] | None = None,
    strict_program_match: bool = True,
    default_human_duration_minutes: float | None = None,
    scenario_name: str = "FIFO vs Priority Queue",
    notes: Iterable[str] | None = None,
    record_trace: bool = False,
    max_trace_steps: int | None = None,
    is_provisional: bool = False,
) -> ComparisonResult:
    """Menjalankan simulasi FIFO dan Priority Queue pada masukan identik."""
    specs = _validate_specs(tickets)
    resolved_calendar = create_default_calendar() if calendar is None else calendar
    title = validate_non_empty_str(scenario_name, "scenario_name")

    fifo_res = run_fifo_simulation(
        specs,
        calendar=resolved_calendar,
        agents=agents,
        max_concurrency=max_concurrency,
        officers=officers,
        strict_program_match=strict_program_match,
        default_human_duration_minutes=default_human_duration_minutes,
        scenario_name=f"{title} (FIFO)",
        record_trace=record_trace,
        max_trace_steps=max_trace_steps,
        is_provisional=is_provisional,
    )
    prio_res = run_priority_simulation(
        specs,
        calendar=resolved_calendar,
        agents=agents,
        max_concurrency=max_concurrency,
        enable_aging=enable_aging,
        aging_threshold_minutes=aging_threshold_minutes,
        allow_cross_priority_help=allow_cross_priority_help,
        duration_tracker=duration_tracker,
        service_configs=service_configs,
        window_size=window_size,
        record_estimates=record_estimates,
        officers=officers,
        strict_program_match=strict_program_match,
        default_human_duration_minutes=default_human_duration_minutes,
        scenario_name=f"{title} (Priority Queue)",
        record_trace=record_trace,
        max_trace_steps=max_trace_steps,
        is_provisional=is_provisional,
    )

    payload = serialize_comparison(
        fifo_res.to_dict(),
        prio_res.to_dict(),
        scenario_name=title,
        input_tickets=[spec.to_dict() for spec in specs],
        notes=notes,
        is_provisional=is_provisional,
    )
    return ComparisonResult(
        scenario_name=title,
        fifo=fifo_res,
        priority_queue=prio_res,
        comparison_payload=payload,
        is_provisional=is_provisional,
    )


__all__ = [
    "ComparisonResult",
    "MODE_FIFO",
    "MODE_PRIORITY_QUEUE",
    "SimulationError",
    "SimulationResult",
    "SimulationTicketSpec",
    "TicketSimulationRecord",
    "compare_fifo_and_priority",
    "create_default_calendar",
    "create_default_scenario_tickets",
    "run_fifo_simulation",
    "run_priority_simulation",
    "specs_from_dicts",
]