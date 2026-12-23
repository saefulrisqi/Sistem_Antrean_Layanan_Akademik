"""Estimator waktu tunggu berbasis simulasi penjadwalan event-driven QDEMIC.

Estimasi dihitung dengan menyalin antrean dan ketersediaan agen AI lalu
mensimulasikan aturan penjadwalan dua putaran, Aging, Moving Average per
layanan, dan kalender operasional menggunakan ``BinaryMinHeap`` internal
(tanpa ``heapq``). Selisih waktu hingga tiket mulai diproses dibulatkan ke
atas dalam menit kalender.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from algorithms.aging import AgingManager
from algorithms.binary_heap import BinaryMinHeap
from algorithms.enums import (
    AIStatus,
    PRIORITY_EXECUTION_ORDER,
    Priority,
    TicketStatus,
)
from algorithms.models import (
    AIAgent,
    EMPTY,
    Identifier,
    Ticket,
    ensure_aware_datetime,
    format_iso_datetime,
    validate_bool,
    validate_identifier,
    validate_positive_number,
)
from algorithms.moving_average import MovingAverageTracker
from algorithms.multi_server_scheduler import MultiServerScheduler
from algorithms.operating_calendar import OperatingCalendar
from algorithms.priority_queue import PriorityQueue

_EVENT_PROMOTE: Final[int] = 0
_EVENT_FINISH: Final[int] = 1
_EVENT_OPEN: Final[int] = 2
_MICROSECONDS_PER_MINUTE: Final[int] = 60_000_000


def _ceil_minutes(delta: timedelta) -> int:
    """Membulatkan selisih waktu ke atas menjadi bilangan bulat menit eksak."""
    total_us = (
        delta.days * 86_400_000_000
        + delta.seconds * 1_000_000
        + delta.microseconds
    )
    if total_us <= 0:
        return 0
    return (total_us + _MICROSECONDS_PER_MINUTE - 1) // _MICROSECONDS_PER_MINUTE


def _duration_to_timedelta(minutes: float) -> timedelta:
    """Mengonversi durasi positif (menit) ke ``timedelta`` minimal 1 mikrodetik."""
    duration = timedelta(minutes=minutes)
    if duration <= timedelta(0):
        return timedelta(microseconds=1)
    return duration


@dataclass
class _SimAgent:
    """Representasi internal satu agen AI di dalam simulasi estimator."""

    code: str
    home_priority: Priority
    is_available: bool
    is_busy: bool
    will_serve_future: bool


@dataclass(frozen=True)
class _SimEvent:
    """Satu peristiwa kronologis pada heap event simulasi."""

    event_id: int
    event_time: datetime
    kind: int
    promo_old_entered_at: datetime
    promo_old_entry_seq: int
    agent_index: int | None = None
    ticket_id: Identifier | None = None
    expected_priority: Priority | None = None
    expected_version: int | None = None
    expected_entry_seq: int | None = None
    expected_aging_started_at: datetime | None = None

    @property
    def sort_key(self) -> tuple[datetime, int, datetime, int, int]:
        """Kunci urutan: waktu, jenis event, urutan masuk lama, lalu ID event."""
        return (
            self.event_time,
            self.kind,
            self.promo_old_entered_at,
            self.promo_old_entry_seq,
            self.event_id,
        )


def _sim_event_key(event: _SimEvent) -> tuple[datetime, int, datetime, int, int]:
    return event.sort_key


def _sim_event_id(event: _SimEvent) -> int:
    return event.event_id


class WaitTimeEstimator:
    """Menghitung perkiraan waktu tunggu tiket hingga mulai diproses agen AI.

    Modul ini menjalankan simulasi non-destruktif yang memperhitungkan:
    * Moving Average durasi aktual per layanan (fallback ``spm_minutes``).
    * Sisa waktu kerja agen sibuk ``max(0, rata-rata - waktu berjalan)``.
    * Prioritas antrean (``HIGH``, ``MEDIUM``, ``LOW``) dan FIFO internal.
    * Bantuan lintas tingkat antaragen serta batas ``max_concurrency``.
    * Kenaikan prioritas otomatis (Aging) selama menunggu.
    * Jam buka, tutup, jeda istirahat, dan hari libur operasional.
    """

    def __init__(
        self,
        scheduler: MultiServerScheduler,
        duration_tracker: MovingAverageTracker,
        *,
        calendar: OperatingCalendar | None = None,
        aging_manager: AgingManager | None = None,
        default_duration_minutes: int | float | None = None,
    ) -> None:
        """Membuat estimator waktu tunggu baru.

        Args:
            scheduler: Instance ``MultiServerScheduler`` sumber status agen AI
                dan batas kapasitas konkurensi.
            duration_tracker: Instance ``MovingAverageTracker`` sumber durasi
                rata-rata dan fallback SPM per layanan.
            calendar: Override kalender operasional (default mengikuti
                ``scheduler.calendar``).
            aging_manager: Override pengelola Aging (default mengikuti
                ``scheduler.aging_manager``).
            default_duration_minutes: Durasi cadangan global opsional bila
                suatu layanan belum memiliki sampel maupun SPM. Default ``None``
                agar durasi tak dikenal tidak menghasilkan angka rekaan.

        Raises:
            TypeError: Jika argumen modul bukan tipe yang sesuai.
            ValueError: Jika ``default_duration_minutes`` bukan angka positif.
        """
        if not isinstance(scheduler, MultiServerScheduler):
            raise TypeError(
                "scheduler harus berupa instance MultiServerScheduler, "
                f"bukan {type(scheduler).__name__}."
            )
        if not isinstance(duration_tracker, MovingAverageTracker):
            raise TypeError(
                "duration_tracker harus berupa instance MovingAverageTracker, "
                f"bukan {type(duration_tracker).__name__}."
            )

        if calendar is None:
            resolved_calendar = scheduler.calendar
        elif isinstance(calendar, OperatingCalendar):
            resolved_calendar = calendar
        else:
            raise TypeError(
                "calendar harus berupa instance OperatingCalendar atau None, "
                f"bukan {type(calendar).__name__}."
            )

        if aging_manager is None:
            resolved_aging = scheduler.aging_manager
        elif isinstance(aging_manager, AgingManager):
            resolved_aging = aging_manager
        else:
            raise TypeError(
                "aging_manager harus berupa instance AgingManager atau None, "
                f"bukan {type(aging_manager).__name__}."
            )

        resolved_default = (
            None
            if default_duration_minutes is None
            else float(
                validate_positive_number(
                    default_duration_minutes, "default_duration_minutes"
                )
            )
        )

        self._scheduler: MultiServerScheduler = scheduler
        self._tracker: MovingAverageTracker = duration_tracker
        self._calendar: OperatingCalendar = resolved_calendar
        self._aging_manager: AgingManager = resolved_aging
        self._default_duration_minutes: float | None = resolved_default

    @property
    def scheduler(self) -> MultiServerScheduler:
        """Penjadwal sumber konfigurasi dan status agen AI."""
        return self._scheduler

    @property
    def duration_tracker(self) -> MovingAverageTracker:
        """Pelacak Moving Average durasi pelayanan per layanan."""
        return self._tracker

    @property
    def calendar(self) -> OperatingCalendar:
        """Kalender operasional yang dipakai selama simulasi."""
        return self._calendar

    @property
    def aging_manager(self) -> AgingManager:
        """Pengelola Aging yang dipakai selama simulasi."""
        return self._aging_manager

    @property
    def default_duration_minutes(self) -> float | None:
        """Durasi fallback global opsional jika sampel dan SPM tidak tersedia."""
        return self._default_duration_minutes

    def estimate_wait(
        self,
        queue: PriorityQueue,
        ticket_id: Identifier,
        now: datetime | str,
        *,
        allow_cross_priority_help: bool = True,
        refresh_aging: bool = True,
    ) -> int | None:
        """Memperkirakan waktu tunggu (menit) satu tiket di dalam antrean.

        Metode ini tidak memutasi ``queue``, ``scheduler``, ataupun riwayat
        ``aging_manager``.

        Args:
            queue: Antrean prioritas aktif saat ini.
            ticket_id: ID tiket target berstatus ``WAITING``.
            now: Waktu acuan evaluasi (timezone-aware / ISO 8601).
            allow_cross_priority_help: Jika ``True``, agen menganggur boleh
                membantu tingkat prioritas lain selama simulasi.
            refresh_aging: Jika ``True``, Aging yang sudah jatuh tempo hingga
                ``now`` diterapkan pada salinan simulasi terlebih dahulu.

        Returns:
            Selisih menit kalender dibulatkan ke atas hingga tiket mulai
            diproses, atau ``None`` jika kapasitas tidak diketahui/tersedia
            atau durasi penghalang tidak diketahui.

        Raises:
            TypeError: Jika ``queue`` bukan instance ``PriorityQueue``.
            KeyError: Jika ``ticket_id`` tidak ditemukan di dalam ``queue``.
            ValueError: Jika ``ticket_id``, ``now``, atau flag tidak valid.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        tid = validate_identifier(ticket_id, "ticket_id")
        validate_bool(allow_cross_priority_help, "allow_cross_priority_help")
        validate_bool(refresh_aging, "refresh_aging")
        now_local = self._to_calendar_tz(now, "now")

        if not queue.contains(tid):
            raise KeyError(
                f"Tiket tidak ditemukan di dalam PriorityQueue: {tid!r}."
            )

        results = self._run_simulation(
            queue=queue,
            now_local=now_local,
            target_ids={tid},
            allow_cross_priority_help=allow_cross_priority_help,
            refresh_aging=refresh_aging,
        )
        return results.get(tid)

    def estimate_for_new_ticket(
        self,
        queue: PriorityQueue,
        ticket: Ticket,
        now: datetime | str,
        *,
        allow_cross_priority_help: bool = True,
        refresh_aging: bool = True,
    ) -> int | None:
        """Memperkirakan waktu tunggu kandidat tiket baru tanpa mengubah antrean.

        Args:
            queue: Antrean prioritas saat ini.
            ticket: Kandidat tiket berstatus ``WAITING`` yang belum masuk antrean.
            now: Waktu acuan evaluasi (timezone-aware / ISO 8601).
            allow_cross_priority_help: Ikutkan aturan bantuan lintas tingkat.
            refresh_aging: Terapkan Aging jatuh tempo pada salinan simulasi.

        Returns:
            Perkiraan menit tunggu dibulatkan ke atas, atau ``None``.

        Raises:
            TypeError: Jika tipe ``queue`` atau ``ticket`` tidak sesuai.
            ValueError: Jika status bukan ``WAITING`` atau ``ticket_id`` sudah
                ada di dalam ``queue``.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        if ticket.status is not TicketStatus.WAITING:
            raise ValueError(
                f"Hanya tiket WAITING yang dapat diestimasi, bukan {ticket.status.value}."
            )
        if queue.contains(ticket.ticket_id):
            raise ValueError(
                f"ticket_id {ticket.ticket_id!r} sudah berada di dalam antrean. "
                "Gunakan estimate_wait()."
            )

        sim_queue = queue.clone()
        inserted = sim_queue.insert(ticket)
        return self.estimate_wait(
            sim_queue,
            inserted.ticket_id,
            now,
            allow_cross_priority_help=allow_cross_priority_help,
            refresh_aging=refresh_aging,
        )

    def estimate_all(
        self,
        queue: PriorityQueue,
        now: datetime | str,
        *,
        allow_cross_priority_help: bool = True,
        refresh_aging: bool = True,
    ) -> dict[Identifier, int | None]:
        """Menghitung estimasi seluruh tiket menunggu dalam satu lintasan simulasi.

        Tidak memutasi ``queue`` maupun state penjadwal.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        validate_bool(allow_cross_priority_help, "allow_cross_priority_help")
        validate_bool(refresh_aging, "refresh_aging")
        now_local = self._to_calendar_tz(now, "now")

        target_ids = {ticket.ticket_id for ticket in queue.iter_tickets()}
        if not target_ids:
            return {}

        return self._run_simulation(
            queue=queue,
            now_local=now_local,
            target_ids=target_ids,
            allow_cross_priority_help=allow_cross_priority_help,
            refresh_aging=refresh_aging,
        )

    def recalculate_all(
        self,
        queue: PriorityQueue,
        now: datetime | str,
        *,
        allow_cross_priority_help: bool = True,
        apply_aging: bool = False,
    ) -> dict[Identifier, int | None]:
        """Memperbarui ``estimated_wait`` seluruh tiket di dalam ``queue``.

        Dipanggil setiap kali terjadi perubahan antrean, kapasitas agen, atau
        jadwal operasional. Secara default hanya memperbarui ``estimated_wait``
        tanpa memutasi prioritas tiket pada antrean asli; set
        ``apply_aging=True`` untuk sekaligus menerapkan promosi Aging yang
        sudah jatuh tempo ke ``queue``.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        validate_bool(allow_cross_priority_help, "allow_cross_priority_help")
        validate_bool(apply_aging, "apply_aging")
        now_local = self._to_calendar_tz(now, "now")

        if apply_aging:
            self._aging_manager.refresh(queue, now_local)

        estimates = self.estimate_all(
            queue,
            now_local,
            allow_cross_priority_help=allow_cross_priority_help,
            refresh_aging=not apply_aging,
        )
        for ticket_id, wait_minutes in estimates.items():
            if queue.contains(ticket_id):
                queue.update_estimated_wait(ticket_id, wait_minutes)
        return estimates

    def get_queue_metrics(
        self,
        queue: PriorityQueue,
        now: datetime | str | None = None,
        *,
        allow_cross_priority_help: bool = True,
    ) -> dict[str, Any]:
        """Mengembalikan ringkasan kapasitas petugas AI, antrean, dan jadwal."""
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        validate_bool(allow_cross_priority_help, "allow_cross_priority_help")

        capacity = self._scheduler.get_capacity_summary()
        agents = self._scheduler.list_agents()
        active_agents = sum(
            1
            for agent in agents
            if agent.enabled and agent.status in (AIStatus.AVAILABLE, AIStatus.BUSY)
        )
        counts = queue.counts_by_priority()

        metrics: dict[str, Any] = {
            "capacity_known": capacity["capacity_known"],
            "total_agents": capacity["total_agents"],
            "enabled_agents": capacity["enabled_agents"],
            "active_agents": active_agents,
            "available_agents": capacity["available_agents"],
            "busy_agents": capacity["busy_agents"],
            "inactive_agents": capacity["inactive_agents"],
            "error_agents": capacity["error_agents"],
            "max_concurrency": capacity["max_concurrency"],
            "remaining_slots": capacity["remaining_slots"],
            "effective_available_slots": capacity["effective_available_slots"],
            "queue_total": queue.size(),
            "queue_by_priority": {
                level.value: counts[level] for level in PRIORITY_EXECUTION_ORDER
            },
            "allow_cross_priority_help": allow_cross_priority_help,
            "aging_threshold_minutes": self._aging_manager.threshold_minutes,
        }

        if now is not None:
            now_local = self._to_calendar_tz(now, "now")
            is_open = self._calendar.is_open(now_local)
            next_open: str | None = None
            if is_open:
                next_open = format_iso_datetime(now_local, to_wib=False)
            elif self._calendar.has_open_schedule(now_local.date()):
                try:
                    next_open = format_iso_datetime(
                        self._calendar.next_open_time(now_local), to_wib=False
                    )
                except ValueError:
                    next_open = None
            metrics["evaluated_at"] = format_iso_datetime(now_local, to_wib=False)
            metrics["is_open"] = is_open
            metrics["next_open_time"] = next_open

        return metrics

    def _run_simulation(
        self,
        *,
        queue: PriorityQueue,
        now_local: datetime,
        target_ids: set[Identifier],
        allow_cross_priority_help: bool,
        refresh_aging: bool,
    ) -> dict[Identifier, int | None]:
        results: dict[Identifier, int | None] = {tid: None for tid in target_ids}
        if not target_ids:
            return results

        if not self._scheduler.capacity_known:
            return results

        max_concurrency = self._scheduler.max_concurrency
        if max_concurrency == 0:
            return results

        raw_agents = self._scheduler.list_agents()
        if not raw_agents:
            return results

        sim_queue = queue.clone()
        if refresh_aging:
            self._aging_manager.refresh(sim_queue, now_local, record_history=False)

        sim_agents, busy_count, event_heap, next_event_id, unknown_duration_at = (
            self._init_simulation_state(raw_agents, now_local)
        )

        if not self._has_capable_agent(
            sim_agents, sim_queue, allow_cross_priority_help, now_local
        ):
            return results

        for priority in (Priority.LOW, Priority.MEDIUM):
            for ticket in sim_queue.iter_tickets(priority):
                event, next_event_id = self._build_promotion_event(
                    ticket, next_event_id, now_local
                )
                if event is not None:
                    event_heap.insert(event)

        remaining_targets = set(target_ids)
        sim_time = now_local
        scheduled_open_at: datetime | None = None

        while remaining_targets:
            if self._calendar.is_open(sim_time):
                busy_count, unknown_duration_at, next_event_id = (
                    self._dispatch_at_time(
                        sim_time=sim_time,
                        now_local=now_local,
                        sim_queue=sim_queue,
                        sim_agents=sim_agents,
                        busy_count=busy_count,
                        max_concurrency=max_concurrency,
                        allow_cross_priority_help=allow_cross_priority_help,
                        remaining_targets=remaining_targets,
                        results=results,
                        event_heap=event_heap,
                        next_event_id=next_event_id,
                        unknown_duration_at=unknown_duration_at,
                    )
                )
                if not remaining_targets:
                    break

            elif (
                scheduled_open_at is None
                and self._can_dispatch_when_open(
                    sim_agents, busy_count, max_concurrency, sim_queue
                )
            ):
                if self._calendar.has_open_schedule(sim_time.date()):
                    try:
                        open_time = self._calendar.next_open_time(sim_time)
                    except ValueError:
                        open_time = None
                    if open_time is not None and open_time > sim_time:
                        event_heap.insert(
                            _SimEvent(
                                event_id=next_event_id,
                                event_time=open_time,
                                kind=_EVENT_OPEN,
                                promo_old_entered_at=now_local,
                                promo_old_entry_seq=-1,
                            )
                        )
                        next_event_id += 1
                        scheduled_open_at = open_time

            next_event = event_heap.peek()
            if next_event is EMPTY:
                break

            next_time = next_event.event_time
            if unknown_duration_at is not None and next_time > unknown_duration_at:
                break

            sim_time = next_time
            while not event_heap.is_empty():
                peeked = event_heap.peek()
                if peeked is EMPTY or peeked.event_time != sim_time:
                    break
                event = event_heap.extract_min()
                if event is EMPTY:
                    break

                if event.kind == _EVENT_PROMOTE:
                    next_event_id = self._apply_promotion_event(
                        event, sim_queue, event_heap, next_event_id, now_local
                    )
                elif event.kind == _EVENT_FINISH:
                    if event.agent_index is not None:
                        agent = sim_agents[event.agent_index]
                        if agent.is_busy:
                            busy_count = max(0, busy_count - 1)
                            agent.is_busy = False
                            agent.is_available = agent.will_serve_future
                elif event.kind == _EVENT_OPEN:
                    scheduled_open_at = None

        return results

    def _init_simulation_state(
        self,
        raw_agents: list[AIAgent],
        now_local: datetime,
    ) -> tuple[
        list[_SimAgent],
        int,
        BinaryMinHeap[_SimEvent],
        int,
        datetime | None,
    ]:
        event_heap: BinaryMinHeap[_SimEvent] = BinaryMinHeap(
            key_func=_sim_event_key,
            id_func=_sim_event_id,
        )
        next_event_id = 1
        sim_agents: list[_SimAgent] = []
        busy_count = 0
        unknown_duration_at: datetime | None = None

        for idx, agent in enumerate(raw_agents):
            is_busy = (
                agent.status is AIStatus.BUSY
                or agent.current_ticket_id is not None
                or agent.current_assignment_id is not None
            )
            will_serve_future = agent.enabled and agent.status in (
                AIStatus.AVAILABLE,
                AIStatus.BUSY,
            )

            if is_busy:
                remaining = self._remaining_busy_minutes(agent, now_local)
                if remaining is None:
                    sim_agents.append(
                        _SimAgent(
                            code=agent.code,
                            home_priority=agent.home_priority,
                            is_available=False,
                            is_busy=True,
                            will_serve_future=will_serve_future,
                        )
                    )
                    busy_count += 1
                    unknown_duration_at = now_local
                elif remaining <= 0.0:
                    sim_agents.append(
                        _SimAgent(
                            code=agent.code,
                            home_priority=agent.home_priority,
                            is_available=will_serve_future,
                            is_busy=False,
                            will_serve_future=will_serve_future,
                        )
                    )
                else:
                    sim_agents.append(
                        _SimAgent(
                            code=agent.code,
                            home_priority=agent.home_priority,
                            is_available=False,
                            is_busy=True,
                            will_serve_future=will_serve_future,
                        )
                    )
                    busy_count += 1
                    finish_time = now_local + _duration_to_timedelta(remaining)
                    event_heap.insert(
                        _SimEvent(
                            event_id=next_event_id,
                            event_time=finish_time,
                            kind=_EVENT_FINISH,
                            promo_old_entered_at=now_local,
                            promo_old_entry_seq=-1,
                            agent_index=idx,
                        )
                    )
                    next_event_id += 1
            else:
                sim_agents.append(
                    _SimAgent(
                        code=agent.code,
                        home_priority=agent.home_priority,
                        is_available=agent.is_available_for_dispatch,
                        is_busy=False,
                        will_serve_future=will_serve_future,
                    )
                )

        return sim_agents, busy_count, event_heap, next_event_id, unknown_duration_at

    def _remaining_busy_minutes(
        self,
        agent: AIAgent,
        now_local: datetime,
    ) -> float | None:
        if agent.current_service_id is None:
            return self._default_duration_minutes

        avg = self._tracker.get_average(
            agent.current_service_id,
            default=self._default_duration_minutes,
        )
        if avg is None:
            return None

        if agent.busy_since is None:
            return avg

        busy_since = self._to_calendar_tz(agent.busy_since, "busy_since")
        elapsed_minutes = max(0.0, (now_local - busy_since).total_seconds() / 60.0)
        return max(0.0, avg - elapsed_minutes)

    def _has_capable_agent(
        self,
        sim_agents: list[_SimAgent],
        sim_queue: PriorityQueue,
        allow_cross_priority_help: bool,
        now_local: datetime,
    ) -> bool:
        capable_priorities = {
            agent.home_priority for agent in sim_agents if agent.will_serve_future
        }
        if not capable_priorities:
            return False
        if allow_cross_priority_help:
            return True

        can_promote_more = self._calendar.has_open_schedule(now_local.date())
        for ticket in sim_queue.iter_tickets():
            prio = ticket.current_priority
            if prio in capable_priorities:
                return True
            if can_promote_more:
                cursor = prio
                while cursor.can_promote:
                    cursor = cursor.promoted
                    if cursor in capable_priorities:
                        return True
        return False

    @staticmethod
    def _can_dispatch_when_open(
        sim_agents: list[_SimAgent],
        busy_count: int,
        max_concurrency: int | None,
        sim_queue: PriorityQueue,
    ) -> bool:
        if sim_queue.is_empty():
            return False
        if max_concurrency is not None and busy_count >= max_concurrency:
            return False
        return any(agent.is_available for agent in sim_agents)

    def _build_promotion_event(
        self,
        ticket: Ticket,
        next_event_id: int,
        now_local: datetime,
    ) -> tuple[_SimEvent | None, int]:
        if (
            ticket.status is not TicketStatus.WAITING
            or not ticket.current_priority.can_promote
            or ticket.aging_started_at is None
            or ticket.queue_entered_at is None
            or ticket.entry_seq is None
        ):
            return None, next_event_id

        promote_at = self._aging_manager.next_promotion_time(ticket)
        if promote_at is None or promote_at <= now_local:
            return None, next_event_id

        event = _SimEvent(
            event_id=next_event_id,
            event_time=promote_at,
            kind=_EVENT_PROMOTE,
            promo_old_entered_at=self._to_calendar_tz(
                ticket.queue_entered_at, "queue_entered_at"
            ),
            promo_old_entry_seq=ticket.entry_seq,
            ticket_id=ticket.ticket_id,
            expected_priority=ticket.current_priority,
            expected_version=ticket.version,
            expected_entry_seq=ticket.entry_seq,
            expected_aging_started_at=self._to_calendar_tz(
                ticket.aging_started_at, "aging_started_at"
            ),
        )
        return event, next_event_id + 1

    def _apply_promotion_event(
        self,
        event: _SimEvent,
        sim_queue: PriorityQueue,
        event_heap: BinaryMinHeap[_SimEvent],
        next_event_id: int,
        now_local: datetime,
    ) -> int:
        if event.ticket_id is None:
            return next_event_id

        current = sim_queue.search_ticket(event.ticket_id)
        if (
            current is None
            or current.status is not TicketStatus.WAITING
            or current.current_priority is not event.expected_priority
            or current.version != event.expected_version
            or current.entry_seq != event.expected_entry_seq
            or current.aging_started_at is None
        ):
            return next_event_id

        current_aging_start = self._to_calendar_tz(
            current.aging_started_at, "aging_started_at"
        )
        if current_aging_start != event.expected_aging_started_at:
            return next_event_id

        target_priority = current.current_priority.promoted
        if target_priority is current.current_priority:
            return next_event_id

        effective_entered_at = (
            event.event_time
            if current.queue_entered_at is None
            or event.event_time >= current.queue_entered_at
            else current.queue_entered_at
        )
        promoted = sim_queue.update_priority(
            current.ticket_id,
            target_priority,
            entered_at=effective_entered_at,
            reset_aging=True,
            aging_started_at=effective_entered_at,
            increment_version=True,
            clear_estimated_wait=True,
        )
        if promoted.current_priority.can_promote:
            follow_up, next_event_id = self._build_promotion_event(
                promoted, next_event_id, now_local
            )
            if follow_up is not None:
                event_heap.insert(follow_up)
        return next_event_id

    def _dispatch_at_time(
        self,
        *,
        sim_time: datetime,
        now_local: datetime,
        sim_queue: PriorityQueue,
        sim_agents: list[_SimAgent],
        busy_count: int,
        max_concurrency: int | None,
        allow_cross_priority_help: bool,
        remaining_targets: set[Identifier],
        results: dict[Identifier, int | None],
        event_heap: BinaryMinHeap[_SimEvent],
        next_event_id: int,
        unknown_duration_at: datetime | None,
    ) -> tuple[int, datetime | None, int]:
        if sim_queue.is_empty():
            return busy_count, unknown_duration_at, next_event_id

        slot_budget = (
            None
            if max_concurrency is None
            else max(0, max_concurrency - busy_count)
        )
        if slot_budget == 0:
            return busy_count, unknown_duration_at, next_event_id

        available_indices = [
            idx for idx, agent in enumerate(sim_agents) if agent.is_available
        ]
        if not available_indices:
            return busy_count, unknown_duration_at, next_event_id

        proposals: list[tuple[int, Ticket]] = []
        leftover_indices: list[int] = []

        # Putaran 1: prioritaskan antrean tingkat utama masing-masing agen.
        for idx in available_indices:
            ticket = sim_queue.extract_min(sim_agents[idx].home_priority)
            if ticket is EMPTY:
                leftover_indices.append(idx)
                continue
            proposals.append((idx, ticket))

        # Putaran 2: agen menganggur membantu prioritas lain sesuai urutan bantuan.
        if allow_cross_priority_help and not sim_queue.is_empty():
            for idx in leftover_indices:
                for target_priority in sim_agents[idx].home_priority.help_order:
                    ticket = sim_queue.extract_min(target_priority)
                    if ticket is not EMPTY:
                        proposals.append((idx, ticket))
                        break

        if not proposals:
            return busy_count, unknown_duration_at, next_event_id

        proposals.sort(
            key=lambda pair: (
                pair[1].current_priority.rank,
                pair[1].queue_entered_at or now_local,
                pair[1].entry_seq or 0,
                sim_agents[pair[0]].code,
            )
        )

        accept_limit = (
            len(proposals)
            if slot_budget is None
            else min(len(proposals), slot_budget)
        )
        accepted = proposals[:accept_limit]
        rejected = proposals[accept_limit:]

        # Kembalikan proposal yang tertahan batas slot ke antrean tanpa mengubah metadata.
        for _, ticket in rejected:
            sim_queue.insert(ticket)

        wait_minutes = _ceil_minutes(sim_time - now_local)
        for idx, ticket in accepted:
            if ticket.ticket_id in remaining_targets:
                results[ticket.ticket_id] = wait_minutes
                remaining_targets.discard(ticket.ticket_id)

            agent = sim_agents[idx]
            agent.is_available = False
            agent.is_busy = True
            busy_count += 1

            avg_minutes = self._tracker.get_average(
                ticket.service_id,
                default=self._default_duration_minutes,
            )
            if avg_minutes is None:
                if unknown_duration_at is None or sim_time < unknown_duration_at:
                    unknown_duration_at = sim_time
            else:
                finish_time = sim_time + _duration_to_timedelta(avg_minutes)
                event_heap.insert(
                    _SimEvent(
                        event_id=next_event_id,
                        event_time=finish_time,
                        kind=_EVENT_FINISH,
                        promo_old_entered_at=now_local,
                        promo_old_entry_seq=-1,
                        agent_index=idx,
                    )
                )
                next_event_id += 1

        return busy_count, unknown_duration_at, next_event_id

    def _to_calendar_tz(self, value: datetime | str, field_name: str) -> datetime:
        return ensure_aware_datetime(value, field_name, to_wib=False).astimezone(
            self._calendar.tz
        )

    def __repr__(self) -> str:
        return (
            f"WaitTimeEstimator(agents={len(self._scheduler.list_agents())}, "
            f"capacity_known={self._scheduler.capacity_known}, "
            f"default_duration={self._default_duration_minutes!r})"
        )


__all__ = ["WaitTimeEstimator"]