"""Penjadwal Multi-Server Priority Queue untuk tujuh agen AI QDEMIC.

Modul ini memisahkan tahap pemilihan kandidat murni (``select_next``) dari
tahap klaim atomik (``claim``) dan penyelesaian hasil AI (``finish_ai``)
sesuai kontrak internal API QDEMIC. Seluruh penugasan bersifat non-preemptive
dan mencegah klaim ganda maupun hasil penugasan terlambat.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any, Final

from algorithms.aging import AgingManager
from algorithms.enums import (
    AIStatus,
    PRIORITY_EXECUTION_ORDER,
    Priority,
    TicketStatus,
)
from algorithms.models import (
    AIAgent,
    Assignment,
    DispatchProposal,
    EMPTY,
    Identifier,
    Ticket,
    ensure_aware_datetime,
    validate_bool,
    validate_identifier,
    validate_int,
    validate_non_empty_str,
)
from algorithms.operating_calendar import OperatingCalendar
from algorithms.priority_queue import PriorityQueue

DEFAULT_AGENT_SPECS: Final[tuple[tuple[int, str, Priority], ...]] = (
    (1, "T-1", Priority.HIGH),
    (2, "T-2", Priority.HIGH),
    (3, "T-3", Priority.HIGH),
    (4, "S-1", Priority.MEDIUM),
    (5, "S-2", Priority.MEDIUM),
    (6, "R-1", Priority.LOW),
    (7, "R-2", Priority.LOW),
)

VALID_AI_OUTCOMES: Final[frozenset[str]] = frozenset(
    {
        "AI",
        "TEMPLATE",
        "ESCALATE",
    }
)


class SchedulingError(RuntimeError):
    """Exception domain penjadwalan dengan kode error selaras kontrak API."""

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


def create_default_agents() -> list[AIAgent]:
    """Membuat konfigurasi awal tujuh identitas agen AI QDEMIC (3/2/2)."""
    return [
        AIAgent(
            agent_id=agent_id,
            code=code,
            home_priority=home_priority,
            status=AIStatus.AVAILABLE,
            enabled=True,
        )
        for agent_id, code, home_priority in DEFAULT_AGENT_SPECS
    ]


def _validate_agent_collection(agents: Iterable[AIAgent]) -> list[AIAgent]:
    """Memvalidasi iterable ``AIAgent`` beserta keunikan ``code`` dan ``agent_id``."""
    if isinstance(agents, (str, bytes)):
        raise ValueError("Daftar agen AI tidak boleh berupa string atau bytes.")

    validated: list[AIAgent] = []
    seen_codes: set[str] = set()
    seen_ids: set[Identifier] = set()

    for agent in agents:
        if not isinstance(agent, AIAgent):
            raise TypeError(
                "Setiap elemen harus berupa instance AIAgent, "
                f"bukan {type(agent).__name__}."
            )
        if agent.code in seen_codes:
            raise ValueError(f"Duplikasi kode agen AI: {agent.code!r}.")
        seen_codes.add(agent.code)
        if agent.agent_id is not None:
            if agent.agent_id in seen_ids:
                raise ValueError(
                    f"Duplikasi agent_id pada agen {agent.code!r}: {agent.agent_id!r}."
                )
            seen_ids.add(agent.agent_id)
        validated.append(agent.copy())

    return validated


class MultiServerScheduler:
    """Penjadwal multi-server untuk agen AI dengan dukungan bantuan lintas tingkat.

    Urutan pengumpulan agen pada kedua putaran menggunakan urutan kode tetap
    (leksikografis). Setelah pasangan sementara terbentuk, kandidat diurutkan
    berdasarkan ``(ticket_priority.rank, queue_entered_at, entry_seq, agent_code)``
    sebelum dibatasi oleh sisa slot konkurensi penyedia AI.
    """

    def __init__(
        self,
        calendar: OperatingCalendar,
        aging_manager: AgingManager | None = None,
        *,
        agents: Iterable[AIAgent] | None = None,
        max_concurrency: int | None = None,
        capacity_known: bool = True,
        initial_assignment_id: int = 1,
    ) -> None:
        """Membuat instance penjadwal multi-server baru.

        Args:
            calendar: Kalender jam operasional aktif.
            aging_manager: Pengelola Aging opsional. Jika ``None``, instance
                ``AgingManager(calendar)`` standar akan dibuat otomatis.
            agents: Daftar agen AI awal. Jika ``None``, tujuh agen awal
                QDEMIC (T-1..T-3, S-1..S-2, R-1..R-2) digunakan. Kirim
                iterable kosong (mis. ``[]``) untuk memulai tanpa agen.
            max_concurrency: Batas permintaan AI serentak global (``None``
                berarti tidak dibatasi di luar jumlah agen aktif).
            capacity_known: Menandai apakah kapasitas eksekusi diketahui.
                Dipakai oleh ``WaitTimeEstimator`` untuk mengembalikan ``None``
                saat kapasitas tidak diketahui.
            initial_assignment_id: Nilai awal ID penugasan otomatis.

        Raises:
            TypeError: Jika tipe ``calendar``, ``aging_manager``, atau elemen
                ``agents`` tidak sesuai.
            ValueError: Jika ``max_concurrency``, ``capacity_known``,
                ``initial_assignment_id``, atau konfigurasi agen tidak valid.
        """
        if not isinstance(calendar, OperatingCalendar):
            raise TypeError(
                "calendar harus berupa instance OperatingCalendar, "
                f"bukan {type(calendar).__name__}."
            )
        if aging_manager is None:
            resolved_aging = AgingManager(calendar)
        else:
            if not isinstance(aging_manager, AgingManager):
                raise TypeError(
                    "aging_manager harus berupa instance AgingManager atau None, "
                    f"bukan {type(aging_manager).__name__}."
                )
            resolved_aging = aging_manager

        self._calendar: OperatingCalendar = calendar
        self._aging_manager: AgingManager = resolved_aging
        self._max_concurrency: int | None = (
            None
            if max_concurrency is None
            else validate_int(max_concurrency, "max_concurrency", min_value=0)
        )
        self._capacity_known: bool = validate_bool(capacity_known, "capacity_known")
        self._next_assignment_id: int = validate_int(
            initial_assignment_id, "initial_assignment_id", min_value=1
        )
        self._agents: dict[str, AIAgent] = {}
        self._assignments: dict[Identifier, Assignment] = {}
        self._active_ticket_assignments: dict[Identifier, Identifier] = {}

        initial_agents = (
            create_default_agents()
            if agents is None
            else _validate_agent_collection(agents)
        )
        seen_busy_tickets: set[Identifier] = set()
        for agent in initial_agents:
            if agent.current_ticket_id is not None:
                if agent.current_ticket_id in seen_busy_tickets:
                    raise ValueError(
                        "Dua agen AI tidak boleh menangani tiket yang sama saat "
                        f"inisialisasi: {agent.current_ticket_id!r}."
                    )
                seen_busy_tickets.add(agent.current_ticket_id)
            self._agents[agent.code] = agent

    @property
    def calendar(self) -> OperatingCalendar:
        """Kalender operasional aktif yang dipakai penjadwal."""
        return self._calendar

    @property
    def aging_manager(self) -> AgingManager:
        """Pengelola Aging yang terhubung ke penjadwal."""
        return self._aging_manager

    @property
    def max_concurrency(self) -> int | None:
        """Batas global permintaan AI serentak, atau ``None`` bila tanpa batas."""
        return self._max_concurrency

    @property
    def capacity_known(self) -> bool:
        """Status apakah kapasitas pemrosesan AI diketahui."""
        return self._capacity_known

    def set_max_concurrency(self, max_concurrency: int | None) -> None:
        """Memperbarui batas permintaan AI serentak oleh administrator."""
        self._max_concurrency = (
            None
            if max_concurrency is None
            else validate_int(max_concurrency, "max_concurrency", min_value=0)
        )

    def set_capacity_known(self, capacity_known: bool) -> None:
        """Mengatur apakah kapasitas eksekusi AI saat ini diketahui."""
        self._capacity_known = validate_bool(capacity_known, "capacity_known")

    def configure_agents(
        self,
        agents: Iterable[AIAgent],
        *,
        keep_busy_disabled: bool = True,
    ) -> None:
        """Mengganti konfigurasi agen AI secara aman tanpa memutus tugas aktif.

        Agen yang sedang ``BUSY`` tidak pernah dipotong:
        * Jika tetap tercantum pada ``agents``, atribut ``enabled`` dan
          ``home_priority`` serta ``agent_id`` diperbarui, tetapi status tugas
          berjalannya tetap dipertahankan.
        * Jika dihilangkan dari ``agents``, agen tetap disimpan dengan
          ``enabled=False`` ketika ``keep_busy_disabled=True``, atau memicu
          ``SchedulingError("AGENT_BUSY", ...)`` ketika ``False``.
        """
        validate_bool(keep_busy_disabled, "keep_busy_disabled")
        incoming = _validate_agent_collection(agents)
        incoming_codes = {agent.code for agent in incoming}

        # Validasi sebelum mutasi state internal.
        for existing in self._agents.values():
            if self._is_agent_busy(existing) and existing.code not in incoming_codes:
                if not keep_busy_disabled:
                    raise SchedulingError(
                        "AGENT_BUSY",
                        f"Agen AI {existing.code!r} sedang memproses tiket "
                        f"{existing.current_ticket_id!r} dan tidak dapat dihapus.",
                    )

        new_agents: dict[str, AIAgent] = {}
        used_ids: set[Identifier] = set()

        for candidate in incoming:
            existing = self._agents.get(candidate.code)
            if existing is not None and self._is_agent_busy(existing):
                resolved_status = (
                    AIStatus.ERROR
                    if candidate.status is AIStatus.ERROR
                    or existing.status is AIStatus.ERROR
                    else AIStatus.BUSY
                )
                merged = existing.copy(
                    agent_id=candidate.agent_id,
                    home_priority=candidate.home_priority,
                    enabled=candidate.enabled,
                    status=resolved_status,
                )
                new_agents[merged.code] = merged
            else:
                if (
                    candidate.current_ticket_id is not None
                    or candidate.current_assignment_id is not None
                ):
                    raise ValueError(
                        f"Agen baru {candidate.code!r} tidak boleh memiliki "
                        "penugasan aktif melalui configure_agents()."
                    )
                new_agents[candidate.code] = candidate

            if new_agents[candidate.code].agent_id is not None:
                aid = new_agents[candidate.code].agent_id
                if aid in used_ids:
                    raise ValueError(f"Duplikasi agent_id setelah konfigurasi: {aid!r}.")
                used_ids.add(aid)

        for existing in self._agents.values():
            if self._is_agent_busy(existing) and existing.code not in new_agents:
                retained = existing.copy(enabled=False)
                if retained.agent_id is not None and retained.agent_id in used_ids:
                    raise ValueError(
                        f"Konflik agent_id dengan agen sibuk yang dipertahankan: "
                        f"{retained.agent_id!r}."
                    )
                if retained.agent_id is not None:
                    used_ids.add(retained.agent_id)
                new_agents[retained.code] = retained

        self._agents = new_agents

    def add_agent(self, agent: AIAgent) -> AIAgent:
        """Menambahkan satu agen AI baru ke konfigurasi penjadwal."""
        if not isinstance(agent, AIAgent):
            raise TypeError(
                f"agent harus berupa instance AIAgent, bukan {type(agent).__name__}."
            )
        if agent.code in self._agents:
            raise ValueError(f"Kode agen AI sudah terdaftar: {agent.code!r}.")
        if (
            agent.current_ticket_id is not None
            or agent.current_assignment_id is not None
        ):
            raise ValueError(
                f"Agen baru {agent.code!r} tidak boleh membawa tiket atau penugasan aktif."
            )
        if agent.agent_id is not None:
            for existing in self._agents.values():
                if existing.agent_id == agent.agent_id:
                    raise ValueError(
                        f"agent_id sudah dipakai agen {existing.code!r}: "
                        f"{agent.agent_id!r}."
                    )
        stored = agent.copy()
        self._agents[stored.code] = stored
        return stored.copy()

    def remove_agent(self, agent_code: str) -> AIAgent:
        """Menghapus agen AI yang tidak sedang memproses tiket.

        Raises:
            KeyError: Jika kode agen tidak ditemukan.
            SchedulingError: Jika agen masih sibuk (``AGENT_BUSY``).
        """
        code = validate_non_empty_str(agent_code, "agent_code")
        existing = self._agents.get(code)
        if existing is None:
            raise KeyError(f"Agen AI tidak ditemukan: {code!r}.")
        if self._is_agent_busy(existing):
            raise SchedulingError(
                "AGENT_BUSY",
                f"Agen AI {code!r} sedang memproses tiket "
                f"{existing.current_ticket_id!r}. Nonaktifkan terlebih dahulu "
                "dengan set_agent_enabled(code, False).",
            )
        return self._agents.pop(code).copy()

    def set_agent_enabled(self, agent_code: str, enabled: bool) -> AIAgent:
        """Mengaktifkan atau menonaktifkan agen AI secara non-preemptive.

        Jika dinonaktifkan saat ``BUSY``, status tetap ``BUSY`` hingga tugas
        saat ini selesai, lalu otomatis beralih menjadi ``INACTIVE``.
        """
        code = validate_non_empty_str(agent_code, "agent_code")
        is_enabled = validate_bool(enabled, "enabled")
        agent = self._require_agent(code)

        if is_enabled:
            new_status = (
                AIStatus.AVAILABLE
                if agent.status is AIStatus.INACTIVE and not self._is_agent_busy(agent)
                else agent.status
            )
        else:
            if self._is_agent_busy(agent) or agent.status is AIStatus.ERROR:
                new_status = agent.status
            else:
                new_status = AIStatus.INACTIVE

        updated = agent.copy(enabled=is_enabled, status=new_status)
        self._agents[code] = updated
        return updated.copy()

    def set_agent_status(self, agent_code: str, status: AIStatus | str) -> AIAgent:
        """Memperbarui status operasional satu agen AI secara tervalidasi."""
        code = validate_non_empty_str(agent_code, "agent_code")
        target = AIStatus.from_value(status)
        agent = self._require_agent(code)
        busy = self._is_agent_busy(agent)

        if target is AIStatus.AVAILABLE and busy:
            raise SchedulingError(
                "AGENT_BUSY",
                f"Agen AI {code!r} masih menangani tiket {agent.current_ticket_id!r} "
                "dan tidak dapat disetel AVAILABLE.",
            )
        if target is AIStatus.BUSY and not busy:
            raise SchedulingError(
                "INVALID_STATE",
                f"Agen AI {code!r} tidak memiliki tugas aktif sehingga tidak "
                "dapat disetel BUSY.",
            )
        if target is AIStatus.INACTIVE and busy:
            raise SchedulingError(
                "AGENT_BUSY",
                f"Agen AI {code!r} sedang bertugas. Gunakan "
                "set_agent_enabled(code, False) agar tugas berjalan selesai dahulu.",
            )

        updated = agent.copy(status=target)
        self._agents[code] = updated
        return updated.copy()

    def get_agent(self, agent_code: str) -> AIAgent | None:
        """Mengembalikan salinan state satu agen AI, atau ``None``."""
        code = validate_non_empty_str(agent_code, "agent_code")
        agent = self._agents.get(code)
        return None if agent is None else agent.copy()

    def list_agents(self, *, only_enabled: bool = False) -> list[AIAgent]:
        """Mengembalikan daftar salinan agen AI dalam urutan kode tetap."""
        validate_bool(only_enabled, "only_enabled")
        return [
            agent.copy()
            for code in sorted(self._agents)
            if not only_enabled or (agent := self._agents[code]).enabled
            for agent in (self._agents[code],)
        ]

    def busy_agent_count(self) -> int:
        """Menghitung jumlah agen yang saat ini sedang menempati slot kerja."""
        return sum(1 for agent in self._agents.values() if self._is_agent_busy(agent))

    def remaining_concurrency_slots(self) -> int | None:
        """Mengembalikan sisa slot konkurensi eksternal, atau ``None`` bila tak dibatasi."""
        if self._max_concurrency is None:
            return None
        return max(0, self._max_concurrency - self.busy_agent_count())

    def get_capacity_summary(self) -> dict[str, Any]:
        """Mengembalikan ringkasan kapasitas agen AI untuk estimator dan UI."""
        total = len(self._agents)
        enabled = 0
        available = 0
        busy = 0
        inactive = 0
        error = 0
        by_priority: dict[str, dict[str, int]] = {
            level.value: {
                "total": 0,
                "enabled": 0,
                "available": 0,
                "busy": 0,
                "inactive": 0,
                "error": 0,
            }
            for level in PRIORITY_EXECUTION_ORDER
        }

        for agent in self._agents.values():
            bucket = by_priority[agent.home_priority.value]
            bucket["total"] += 1
            if agent.enabled:
                enabled += 1
                bucket["enabled"] += 1
            if agent.status is AIStatus.AVAILABLE and agent.enabled and not self._is_agent_busy(agent):
                available += 1
                bucket["available"] += 1
            elif self._is_agent_busy(agent):
                busy += 1
                bucket["busy"] += 1
                if agent.status is AIStatus.ERROR:
                    error += 1
                    bucket["error"] += 1
            elif agent.status is AIStatus.ERROR:
                error += 1
                bucket["error"] += 1
            else:
                inactive += 1
                bucket["inactive"] += 1

        remaining_slots = self.remaining_concurrency_slots()
        if not self._capacity_known:
            effective_slots: int | None = None
        elif remaining_slots is None:
            effective_slots = available
        else:
            effective_slots = min(available, remaining_slots)

        return {
            "capacity_known": self._capacity_known,
            "total_agents": total,
            "enabled_agents": enabled,
            "available_agents": available,
            "busy_agents": busy,
            "inactive_agents": inactive,
            "error_agents": error,
            "max_concurrency": self._max_concurrency,
            "remaining_slots": remaining_slots,
            "effective_available_slots": effective_slots,
            "by_priority": by_priority,
        }

    def select_next(
        self,
        queue: PriorityQueue,
        now: datetime | str,
        *,
        refresh_aging: bool = True,
        allow_cross_priority_help: bool = True,
        max_slots: int | None = None,
    ) -> list[DispatchProposal]:
        """Mengusulkan pasangan tiket-ke-agen tanpa memutasi antrean atau agen.

        Mengikuti dua putaran penugasan pada ``ALGORITMA.md``:
        1. Putaran 1: pasangkan agen ``enabled`` dan ``AVAILABLE`` (dalam urutan
           kode tetap) ke tiket terdepan pada tingkat prioritas utamanya.
        2. Putaran 2: pasangkan agen tersisa ke tiket tertinggi yang belum
           terpilih sesuai ``help_order`` (bila ``allow_cross_priority_help=True``).
        3. Urutkan seluruh pasangan sementara berdasarkan
           ``(ticket_priority.rank, queue_entered_at, entry_seq, agent_code)``.
        4. Potong hasil sesuai sisa slot konkurensi (dan ``max_slots`` bila diisi).

        Returns:
            Daftar ``DispatchProposal`` berurutan. Kosong jika layanan tutup,
            antrean kosong, tidak ada agen tersedia, atau slot habis.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        validate_bool(refresh_aging, "refresh_aging")
        validate_bool(allow_cross_priority_help, "allow_cross_priority_help")
        if max_slots is not None:
            validate_int(max_slots, "max_slots", min_value=0)

        now_local = self._to_calendar_tz(now, "now")
        if not self._calendar.is_open(now_local):
            return []

        slot_budget = self._compute_slot_budget(max_slots)
        if slot_budget == 0:
            return []

        available_agents = sorted(
            (
                agent
                for agent in self._agents.values()
                if agent.is_available_for_dispatch
            ),
            key=lambda agent: agent.code,
        )
        if not available_agents or queue.is_empty():
            return []

        working_queue = queue.clone()
        if refresh_aging:
            self._aging_manager.refresh(working_queue, now_local, record_history=False)

        proposals: list[DispatchProposal] = []
        leftover_agents: list[AIAgent] = []

        # Putaran 1: prioritaskan antrean tingkat utama masing-masing agen.
        for agent in available_agents:
            ticket = working_queue.extract_min(agent.home_priority)
            if ticket is EMPTY:
                leftover_agents.append(agent)
                continue
            proposals.append(
                self._build_proposal(agent, ticket, is_cross_priority_help=False)
            )

        # Putaran 2: agen menganggur membantu tingkat lain sesuai urutan bantuan.
        if allow_cross_priority_help and not working_queue.is_empty():
            for agent in leftover_agents:
                for target_priority in agent.home_priority.help_order:
                    ticket = working_queue.extract_min(target_priority)
                    if ticket is not EMPTY:
                        proposals.append(
                            self._build_proposal(
                                agent, ticket, is_cross_priority_help=True
                            )
                        )
                        break

        proposals.sort(
            key=lambda prop: (
                prop.ticket_priority.rank,
                prop.queue_entered_at,
                prop.entry_seq,
                prop.agent_code,
            )
        )

        if slot_budget is not None and len(proposals) > slot_budget:
            return proposals[:slot_budget]
        return proposals

    def claim(
        self,
        queue: PriorityQueue,
        ticket_id: Identifier,
        agent_code: str,
        now: datetime | str,
        *,
        expected_version: int | None = None,
        assignment_id: Identifier | None = None,
        require_open: bool = True,
        refresh_aging: bool = True,
    ) -> tuple[Ticket, Assignment]:
        """Mengklaim satu tiket secara atomik ke satu agen AI di memori.

        Memverifikasi ulang jam buka, status agen, batas konkurensi, keberadaan
        tiket, status ``WAITING``, dan ``expected_version`` sebelum mengeluarkan
        tiket dari heap serta membuat ``Assignment``.

        Returns:
            Tuple ``(claimed_ticket, assignment)`` berupa salinan defensif.

        Raises:
            SchedulingError: Jika salah satu syarat klaim gagal.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        tid = validate_identifier(ticket_id, "ticket_id")
        code = validate_non_empty_str(agent_code, "agent_code")
        validate_bool(require_open, "require_open")
        validate_bool(refresh_aging, "refresh_aging")
        if expected_version is not None:
            validate_int(expected_version, "expected_version", min_value=1)
        now_local = self._to_calendar_tz(now, "now")

        if require_open and not self._calendar.is_open(now_local):
            raise SchedulingError(
                "SERVICE_CLOSED",
                f"Layanan sedang tutup pada {now_local.isoformat()}.",
            )

        if refresh_aging:
            self._aging_manager.refresh(queue, now_local)

        agent = self._agents.get(code)
        if agent is None:
            raise SchedulingError(
                "AGENT_NOT_FOUND",
                f"Agen AI {code!r} tidak terdaftar.",
            )
        if not agent.is_available_for_dispatch:
            raise SchedulingError(
                "AGENT_UNAVAILABLE",
                f"Agen AI {code!r} tidak tersedia untuk menerima tugas "
                f"(enabled={agent.enabled}, status={agent.status.value}).",
            )

        remaining = self.remaining_concurrency_slots()
        if remaining is not None and remaining <= 0:
            raise SchedulingError(
                "CONCURRENCY_LIMIT",
                f"Batas konkurensi AI ({self._max_concurrency}) sedang penuh.",
            )

        if tid in self._active_ticket_assignments or any(
            a.current_ticket_id == tid for a in self._agents.values()
        ):
            raise SchedulingError(
                "ALREADY_ASSIGNED",
                f"Tiket {tid!r} sudah sedang diproses oleh agen AI lain.",
            )

        ticket = queue.search_ticket(tid)
        if ticket is None:
            raise SchedulingError(
                "NOT_FOUND",
                f"Tiket {tid!r} tidak ditemukan di dalam antrean WAITING.",
            )
        if ticket.status is not TicketStatus.WAITING:
            raise SchedulingError(
                "INVALID_STATE",
                f"Tiket {tid!r} berstatus {ticket.status.value}, bukan WAITING.",
            )
        if expected_version is not None and ticket.version != expected_version:
            raise SchedulingError(
                "STALE_VERSION",
                f"Versi tiket {tid!r} sudah berubah (diharapkan "
                f"{expected_version}, saat ini {ticket.version}).",
            )

        resolved_aid, next_aid = self._resolve_assignment_id(assignment_id)

        removed = queue.remove(tid)
        if removed is EMPTY:
            raise SchedulingError(
                "NOT_FOUND",
                f"Tiket {tid!r} tidak lagi berada di dalam antrean WAITING.",
            )

        assignment = Assignment(
            assignment_id=resolved_aid,
            ticket_id=removed.ticket_id,
            agent_code=agent.code,
            agent_id=agent.agent_id,
            assigned_at=now_local,
            started_at=now_local,
        )
        claimed_ticket = removed.copy(
            status=TicketStatus.AI_PROCESSING,
            assigned_agent=agent.code,
            queue_entered_at=None,
            aging_started_at=None,
            estimated_wait=None,
            started_at=removed.started_at or now_local,
            version=removed.version + 1,
        )
        busy_agent = agent.copy(
            status=AIStatus.BUSY,
            current_ticket_id=removed.ticket_id,
            current_assignment_id=resolved_aid,
            current_service_id=removed.service_id,
            busy_since=now_local,
        )

        self._agents[code] = busy_agent
        self._assignments[resolved_aid] = assignment
        self._active_ticket_assignments[removed.ticket_id] = resolved_aid
        self._next_assignment_id = next_aid
        return claimed_ticket.copy(), assignment.copy()

    def dispatch_available(
        self,
        queue: PriorityQueue,
        now: datetime | str,
        *,
        refresh_aging: bool = True,
        allow_cross_priority_help: bool = True,
        max_slots: int | None = None,
    ) -> list[tuple[Ticket, Assignment]]:
        """Menjalankan ``select_next`` lalu mengklaim seluruh pasangan yang sah."""
        now_local = self._to_calendar_tz(now, "now")
        if refresh_aging:
            self._aging_manager.refresh(queue, now_local)

        proposals = self.select_next(
            queue,
            now_local,
            refresh_aging=False,
            allow_cross_priority_help=allow_cross_priority_help,
            max_slots=max_slots,
        )

        claimed_results: list[tuple[Ticket, Assignment]] = []
        for proposal in proposals:
            try:
                result = self.claim(
                    queue,
                    proposal.ticket_id,
                    proposal.agent_code,
                    now_local,
                    expected_version=proposal.ticket_version,
                    require_open=True,
                    refresh_aging=False,
                )
            except SchedulingError:
                continue
            claimed_results.append(result)
        return claimed_results

    def finish_ai(
        self,
        assignment_id: Identifier,
        ticket: Ticket,
        outcome: str,
        ended_at: datetime | str,
        *,
        reason: str | None = None,
        agent_failed: bool = False,
    ) -> tuple[Ticket, Assignment]:
        """Menyelesaikan satu penugasan AI aktif dan membebaskan agen terkait.

        Tetap diizinkan di luar jam operasional agar pekerjaan yang sudah
        dimulai dapat dituntaskan secara non-preemptive.

        Args:
            assignment_id: ID penugasan AI yang masih terbuka.
            ticket: Objek tiket berstatus ``AI_PROCESSING`` yang sesuai.
            outcome: Salah satu dari ``"AI"``, ``"TEMPLATE"``, atau ``"ESCALATE"``.
            ended_at: Waktu selesai penugasan (timezone-aware).
            reason: Alasan opsional (misalnya alasan eskalasi).
            agent_failed: Jika ``True``, status agen ditandai ``ERROR``
                setelah tugas dilepas.

        Returns:
            Tuple ``(updated_ticket, closed_assignment)`` berupa salinan defensif.

        Raises:
            TypeError: Jika ``ticket`` bukan instance ``Ticket``.
            ValueError: Jika ``outcome``, ``ended_at``, atau ``reason`` tidak valid.
            SchedulingError: Jika penugasan tidak ditemukan, sudah ditutup, atau
                tidak cocok dengan ``ticket``.
        """
        aid = validate_identifier(assignment_id, "assignment_id")
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        outcome_code = validate_non_empty_str(outcome, "outcome")
        if outcome_code not in VALID_AI_OUTCOMES:
            allowed = ", ".join(sorted(VALID_AI_OUTCOMES))
            raise ValueError(
                f"Nilai outcome tidak valid: {outcome_code!r}. Pilihan sah: {allowed}."
            )
        validate_bool(agent_failed, "agent_failed")
        normalized_reason = (
            None if reason is None else validate_non_empty_str(reason, "reason")
        )
        ended_local = self._to_calendar_tz(ended_at, "ended_at")

        assignment = self._assignments.get(aid)
        if assignment is None:
            raise SchedulingError(
                "NOT_FOUND",
                f"Penugasan AI dengan ID {aid!r} tidak ditemukan.",
            )
        if not assignment.is_ai_assignment:
            raise SchedulingError(
                "INVALID_STATE",
                f"Penugasan {aid!r} bukan penugasan agen AI.",
            )
        if not assignment.is_open:
            raise SchedulingError(
                "ASSIGNMENT_CLOSED",
                f"Penugasan AI {aid!r} sudah ditutup sebelumnya.",
            )
        if ticket.ticket_id != assignment.ticket_id:
            raise SchedulingError(
                "TICKET_MISMATCH",
                f"Tiket {ticket.ticket_id!r} tidak cocok dengan penugasan "
                f"{aid!r} ({assignment.ticket_id!r}).",
            )
        if ticket.status is not TicketStatus.AI_PROCESSING:
            raise SchedulingError(
                "INVALID_STATE",
                f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value}, "
                "bukan AI_PROCESSING.",
            )
        if ticket.assigned_agent != assignment.agent_code:
            raise SchedulingError(
                "AGENT_MISMATCH",
                f"Tiket {ticket.ticket_id!r} ditugaskan ke "
                f"{ticket.assigned_agent!r}, bukan {assignment.agent_code!r}.",
            )

        closed_assignment = assignment.copy(
            ended_at=ended_local,
            outcome=outcome_code,
            reason=normalized_reason,
        )
        new_status = (
            TicketStatus.ESCALATED
            if outcome_code == "ESCALATE"
            else TicketStatus.AI_RESPONDED
        )
        updated_ticket = ticket.copy(
            status=new_status,
            assigned_agent=None,
            version=ticket.version + 1,
        )

        self._assignments[aid] = closed_assignment
        self._active_ticket_assignments.pop(ticket.ticket_id, None)

        if assignment.agent_code is not None and assignment.agent_code in self._agents:
            agent = self._agents[assignment.agent_code]
            if agent_failed:
                next_status = AIStatus.ERROR
            elif not agent.enabled:
                next_status = AIStatus.INACTIVE
            elif agent.status is AIStatus.ERROR:
                next_status = AIStatus.ERROR
            else:
                next_status = AIStatus.AVAILABLE

            self._agents[assignment.agent_code] = agent.copy(
                status=next_status,
                current_ticket_id=None,
                current_assignment_id=None,
                current_service_id=None,
                busy_since=None,
            )

        return updated_ticket.copy(), closed_assignment.copy()

    def get_assignment(self, assignment_id: Identifier) -> Assignment | None:
        """Mengembalikan salinan satu rekaman penugasan AI, atau ``None``."""
        aid = validate_identifier(assignment_id, "assignment_id")
        assignment = self._assignments.get(aid)
        return None if assignment is None else assignment.copy()

    def list_open_assignments(self) -> list[Assignment]:
        """Mengembalikan daftar seluruh penugasan AI yang masih terbuka."""
        return [
            assignment.copy()
            for assignment in self._assignments.values()
            if assignment.is_open
        ]

    def list_assignments(self) -> list[Assignment]:
        """Mengembalikan seluruh riwayat penugasan AI yang pernah dibuat."""
        return [assignment.copy() for assignment in self._assignments.values()]

    def validate_invariants(self) -> bool:
        """Memverifikasi tidak ada penugasan ganda serta konsistensi state agen."""
        seen_busy_tickets: set[Identifier] = set()
        open_assignments_seen: set[Identifier] = set()

        for agent in self._agents.values():
            if agent.current_ticket_id is not None:
                if agent.current_ticket_id in seen_busy_tickets:
                    return False
                seen_busy_tickets.add(agent.current_ticket_id)
                if agent.status is AIStatus.AVAILABLE:
                    return False
            if agent.current_assignment_id is not None:
                assignment = self._assignments.get(agent.current_assignment_id)
                if assignment is None or not assignment.is_open:
                    return False
                if assignment.agent_code != agent.code:
                    return False
                if assignment.ticket_id != agent.current_ticket_id:
                    return False
                if (
                    self._active_ticket_assignments.get(assignment.ticket_id)
                    != assignment.assignment_id
                ):
                    return False
                open_assignments_seen.add(assignment.assignment_id)

        for tid, aid in self._active_ticket_assignments.items():
            assignment = self._assignments.get(aid)
            if assignment is None or not assignment.is_open or assignment.ticket_id != tid:
                return False
            if assignment.agent_code not in self._agents:
                return False
            agent = self._agents[assignment.agent_code]
            if agent.current_assignment_id != aid or agent.current_ticket_id != tid:
                return False
            open_assignments_seen.add(aid)

        actual_open = {
            aid for aid, assignment in self._assignments.items() if assignment.is_open
        }
        return actual_open == open_assignments_seen

    def _compute_slot_budget(self, max_slots: int | None) -> int | None:
        remaining = self.remaining_concurrency_slots()
        if remaining is None:
            return max_slots
        if max_slots is None:
            return remaining
        return min(remaining, max_slots)

    def _build_proposal(
        self,
        agent: AIAgent,
        ticket: Ticket,
        *,
        is_cross_priority_help: bool,
    ) -> DispatchProposal:
        if ticket.queue_entered_at is None or ticket.entry_seq is None:
            raise ValueError(
                f"Tiket {ticket.ticket_id!r} tidak memiliki metadata antrean lengkap."
            )
        reason = (
            f"Bantuan lintas tingkat oleh agen {agent.code} "
            f"({agent.home_priority.value} -> {ticket.current_priority.value})."
            if is_cross_priority_help
            else f"Prioritas utama agen {agent.code} ({agent.home_priority.value})."
        )
        return DispatchProposal(
            ticket_id=ticket.ticket_id,
            ticket_number=ticket.ticket_number,
            ticket_priority=ticket.current_priority,
            agent_code=agent.code,
            agent_home_priority=agent.home_priority,
            is_cross_priority_help=is_cross_priority_help,
            queue_entered_at=ticket.queue_entered_at,
            entry_seq=ticket.entry_seq,
            ticket_version=ticket.version,
            reason=reason,
        )

    def _require_agent(self, code: str) -> AIAgent:
        agent = self._agents.get(code)
        if agent is None:
            raise KeyError(f"Agen AI tidak ditemukan: {code!r}.")
        return agent

    def _resolve_assignment_id(
        self,
        requested: Identifier | None,
    ) -> tuple[Identifier, int]:
        if requested is None:
            aid = self._next_assignment_id
            while aid in self._assignments:
                aid += 1
            return (aid, aid + 1)

        aid = validate_identifier(requested, "assignment_id")
        if aid in self._assignments:
            raise SchedulingError(
                "DUPLICATE_ASSIGNMENT",
                f"assignment_id {aid!r} sudah pernah digunakan.",
            )
        next_aid = (
            max(self._next_assignment_id, aid + 1)
            if isinstance(aid, int)
            else self._next_assignment_id
        )
        return (aid, next_aid)

    @staticmethod
    def _is_agent_busy(agent: AIAgent) -> bool:
        return (
            agent.status is AIStatus.BUSY
            or agent.current_ticket_id is not None
            or agent.current_assignment_id is not None
        )

    def _to_calendar_tz(self, value: datetime | str, field_name: str) -> datetime:
        return ensure_aware_datetime(value, field_name, to_wib=False).astimezone(
            self._calendar.tz
        )

    def __repr__(self) -> str:
        return (
            f"MultiServerScheduler(agents={len(self._agents)}, "
            f"busy={self.busy_agent_count()}, "
            f"max_concurrency={self._max_concurrency!r})"
        )


__all__ = [
    "DEFAULT_AGENT_SPECS",
    "MultiServerScheduler",
    "SchedulingError",
    "VALID_AI_OUTCOMES",
    "create_default_agents",
]