"""Mekanisme Aging berbasis event dengan Binary Min-Heap internal untuk QDEMIC.

Setiap ambang menit operasional (default 180 menit), tiket ``WAITING`` di bawah
``HIGH`` dinaikkan satu tingkat prioritas dan dimasukkan ke belakang antrean
tingkat barunya tanpa mengubah ``ticket_number``. Modul ini tidak menggunakan
``heapq`` dan memverifikasi versi serta state tiket agar bersifat idempoten.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from algorithms.binary_heap import BinaryMinHeap
from algorithms.enums import Priority, TicketStatus
from algorithms.models import (
    EMPTY,
    Identifier,
    PromotionEvent,
    Ticket,
    ensure_aware_datetime,
    validate_bool,
    validate_positive_number,
)
from algorithms.operating_calendar import OperatingCalendar
from algorithms.priority_queue import PriorityQueue

DEFAULT_AGING_THRESHOLD_MINUTES: Final[int] = 180
_PROMOTABLE_PRIORITIES: Final[tuple[Priority, ...]] = (
    Priority.LOW,
    Priority.MEDIUM,
)


@dataclass(frozen=True)
class _AgingEvent:
    """Satu kandidat peristiwa kenaikan prioritas di dalam heap peristiwa."""

    event_id: int
    promote_at: datetime
    old_queue_entered_at: datetime
    old_entry_seq: int
    ticket_id: Identifier
    expected_priority: Priority
    expected_version: int
    expected_aging_started_at: datetime

    @property
    def sort_key(self) -> tuple[datetime, datetime, int]:
        """Kunci urutan kronologis dan pemecah seri masuk lama."""
        return (self.promote_at, self.old_queue_entered_at, self.old_entry_seq)


def _event_sort_key(event: _AgingEvent) -> tuple[datetime, datetime, int]:
    return event.sort_key


def _event_id_key(event: _AgingEvent) -> int:
    return event.event_id


class AgingManager:
    """Pengelola kenaikan prioritas otomatis berdasarkan jam operasional.

    Seluruh evaluasi memakai timezone milik ``OperatingCalendar`` (default WIB
    UTC+07:00) dan aritmetika ``timedelta`` eksak agar tidak terjadi galat
    pembulatan floating point pada batas ambang.
    """

    def __init__(
        self,
        calendar: OperatingCalendar,
        *,
        threshold_minutes: int | float = DEFAULT_AGING_THRESHOLD_MINUTES,
    ) -> None:
        """Membuat pengelola Aging baru.

        Args:
            calendar: Kalender jam operasional aktif.
            threshold_minutes: Ambang menit operasional untuk naik satu tingkat
                (default: 180 menit).

        Raises:
            TypeError: Jika ``calendar`` bukan instance ``OperatingCalendar``.
            ValueError: Jika ``threshold_minutes`` bukan angka positif terbatas.
        """
        if not isinstance(calendar, OperatingCalendar):
            raise TypeError(
                "calendar harus berupa instance OperatingCalendar, "
                f"bukan {type(calendar).__name__}."
            )
        validated_threshold = validate_positive_number(
            threshold_minutes, "threshold_minutes"
        )
        self._calendar: OperatingCalendar = calendar
        self._threshold_minutes: int | float = validated_threshold
        self._threshold_duration: timedelta = timedelta(minutes=validated_threshold)
        self._history: list[PromotionEvent] = []

    @property
    def calendar(self) -> OperatingCalendar:
        """Kalender operasional yang digunakan untuk perhitungan Aging."""
        return self._calendar

    @property
    def threshold_minutes(self) -> int | float:
        """Ambang menit operasional per satu kali kenaikan prioritas."""
        return self._threshold_minutes

    @property
    def threshold_duration(self) -> timedelta:
        """Ambang durasi operasional eksak dalam bentuk ``timedelta``."""
        return self._threshold_duration

    def next_promotion_time(self, ticket: Ticket) -> datetime | None:
        """Menghitung waktu tepat promosi berikutnya untuk satu tiket.

        Returns:
            ``datetime`` timezone-aware sesuai timezone kalender jika tiket
            memenuhi syarat promosi, atau ``None`` jika tiket bukan ``WAITING``,
            sudah berprioritas ``HIGH``, tidak memiliki ``aging_started_at``,
            atau kalender tidak memiliki jadwal buka dari tanggal tersebut.

        Raises:
            TypeError: Jika ``ticket`` bukan instance ``Ticket``.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        if ticket.status is not TicketStatus.WAITING:
            return None
        if not ticket.current_priority.can_promote:
            return None
        if ticket.aging_started_at is None:
            return None

        aging_start = self._to_calendar_tz(ticket.aging_started_at, "aging_started_at")
        if not self._calendar.has_open_schedule(aging_start.date()):
            return None

        return self._calendar.add_working_duration(
            aging_start, self._threshold_duration
        )

    def elapsed_working_minutes(
        self,
        ticket: Ticket,
        now: datetime | str,
    ) -> float:
        """Menghitung menit operasional yang telah berjalan sejak awal Aging.

        Mengembalikan ``0.0`` jika tiket bukan ``WAITING``, tidak memiliki
        ``aging_started_at``, atau ``now`` lebih awal dari ``aging_started_at``.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        now_local = self._to_calendar_tz(now, "now")
        if ticket.status is not TicketStatus.WAITING or ticket.aging_started_at is None:
            return 0.0

        aging_start = self._to_calendar_tz(ticket.aging_started_at, "aging_started_at")
        if now_local <= aging_start:
            return 0.0

        return self._calendar.working_minutes(aging_start, now_local)

    def remaining_working_minutes(
        self,
        ticket: Ticket,
        now: datetime | str,
    ) -> float | None:
        """Menghitung sisa menit operasional menuju promosi berikutnya.

        Returns:
            Sisa menit non-negatif (``0.0`` jika ambang sudah terlewati), atau
            ``None`` jika tiket tidak memenuhi syarat promosi.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        now_local = self._to_calendar_tz(now, "now")
        if (
            ticket.status is not TicketStatus.WAITING
            or not ticket.current_priority.can_promote
            or ticket.aging_started_at is None
        ):
            return None

        aging_start = self._to_calendar_tz(ticket.aging_started_at, "aging_started_at")
        if now_local <= aging_start:
            return float(self._threshold_minutes)

        elapsed = self._calendar.working_duration(aging_start, now_local)
        remaining = self._threshold_duration - elapsed
        if remaining <= timedelta(0):
            return 0.0
        return remaining.total_seconds() / 60.0

    def refresh(
        self,
        queue: PriorityQueue,
        now: datetime | str,
        *,
        record_history: bool = True,
    ) -> list[PromotionEvent]:
        """Memproses seluruh promosi Aging yang jatuh tempo hingga ``now``.

        Seluruh kandidat promosi dikumpulkan ke dalam ``BinaryMinHeap`` event
        lalu diproses berurutan dari ambang paling awal. Jika tiket hasil
        promosi masih berada di tingkat ``MEDIUM`` dan ambang berikutnya juga
        ``<= now``, peristiwa lanjutannya langsung dijadwalkan ke heap event.

        Args:
            queue: Instance ``PriorityQueue`` yang akan diperbarui.
            now: Waktu evaluasi saat ini (timezone-aware / ISO 8601).
            record_history: Jika ``True``, setiap event yang diterapkan ikut
                dicatat ke riwayat internal ``AgingManager``.

        Returns:
            Daftar ``PromotionEvent`` yang benar-benar diterapkan pada panggilan
            ini secara kronologis.

        Raises:
            TypeError: Jika ``queue`` bukan instance ``PriorityQueue``.
            ValueError: Jika ``now`` tidak valid atau bukan timezone-aware.
        """
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        validate_bool(record_history, "record_history")
        now_local = self._to_calendar_tz(now, "now")

        event_heap: BinaryMinHeap[_AgingEvent] = BinaryMinHeap(
            key_func=_event_sort_key,
            id_func=_event_id_key,
        )
        next_event_id = 1

        for priority in _PROMOTABLE_PRIORITIES:
            for ticket in queue.iter_tickets(priority):
                event = self._build_event(ticket, next_event_id, now_local)
                if event is not None:
                    event_heap.insert(event)
                    next_event_id += 1

        applied_events: list[PromotionEvent] = []

        while not event_heap.is_empty():
            event = event_heap.extract_min()
            if event is EMPTY:
                break

            current = queue.search_ticket(event.ticket_id)
            if current is None or not self._is_event_still_valid(current, event):
                continue

            target_priority = current.current_priority.promoted
            if target_priority is current.current_priority:
                continue

            effective_entered_at = (
                event.promote_at
                if current.queue_entered_at is None
                or event.promote_at >= current.queue_entered_at
                else current.queue_entered_at
            )

            old_entered_at = (
                current.queue_entered_at
                if current.queue_entered_at is not None
                else event.old_queue_entered_at
            )
            old_entry_seq = (
                current.entry_seq
                if current.entry_seq is not None
                else event.old_entry_seq
            )

            promoted_ticket = queue.update_priority(
                current.ticket_id,
                target_priority,
                entered_at=effective_entered_at,
                reset_aging=True,
                aging_started_at=effective_entered_at,
                increment_version=True,
                clear_estimated_wait=True,
            )

            if (
                promoted_ticket.queue_entered_at is None
                or promoted_ticket.entry_seq is None
            ):
                raise RuntimeError(
                    "Tiket hasil promosi tidak memiliki queue_entered_at atau "
                    f"entry_seq: {promoted_ticket.ticket_id!r}."
                )

            record = PromotionEvent(
                ticket_id=promoted_ticket.ticket_id,
                ticket_number=promoted_ticket.ticket_number,
                from_priority=event.expected_priority,
                to_priority=target_priority,
                promoted_at=event.promote_at,
                old_queue_entered_at=old_entered_at,
                new_queue_entered_at=promoted_ticket.queue_entered_at,
                old_entry_seq=old_entry_seq,
                new_entry_seq=promoted_ticket.entry_seq,
                ticket_version=promoted_ticket.version,
            )
            applied_events.append(record)
            if record_history:
                self._history.append(record)

            if promoted_ticket.current_priority.can_promote:
                follow_up = self._build_event(
                    promoted_ticket, next_event_id, now_local
                )
                if follow_up is not None:
                    event_heap.insert(follow_up)
                    next_event_id += 1

        return applied_events

    def preview_promotions(
        self,
        queue: PriorityQueue,
        until: datetime | str,
    ) -> list[PromotionEvent]:
        """Mensimulasikan promosi Aging hingga ``until`` tanpa mengubah antrean."""
        if not isinstance(queue, PriorityQueue):
            raise TypeError(
                "queue harus berupa instance PriorityQueue, "
                f"bukan {type(queue).__name__}."
            )
        cloned_queue = queue.clone()
        return self.refresh(cloned_queue, until, record_history=False)

    def history(self) -> list[PromotionEvent]:
        """Mengembalikan salinan seluruh ``PromotionEvent`` yang pernah dicatat."""
        return list(self._history)

    def clear_history(self) -> None:
        """Menghapus riwayat ``PromotionEvent`` yang tersimpan di memori."""
        self._history.clear()

    def _build_event(
        self,
        ticket: Ticket,
        event_id: int,
        now_local: datetime,
    ) -> _AgingEvent | None:
        if (
            ticket.status is not TicketStatus.WAITING
            or not ticket.current_priority.can_promote
            or ticket.aging_started_at is None
            or ticket.queue_entered_at is None
            or ticket.entry_seq is None
        ):
            return None

        promote_at = self.next_promotion_time(ticket)
        if promote_at is None or promote_at > now_local:
            return None

        return _AgingEvent(
            event_id=event_id,
            promote_at=promote_at,
            old_queue_entered_at=self._to_calendar_tz(
                ticket.queue_entered_at, "queue_entered_at"
            ),
            old_entry_seq=ticket.entry_seq,
            ticket_id=ticket.ticket_id,
            expected_priority=ticket.current_priority,
            expected_version=ticket.version,
            expected_aging_started_at=self._to_calendar_tz(
                ticket.aging_started_at, "aging_started_at"
            ),
        )

    def _is_event_still_valid(
        self,
        current: Ticket,
        event: _AgingEvent,
    ) -> bool:
        if current.status is not TicketStatus.WAITING:
            return False
        if current.current_priority is not event.expected_priority:
            return False
        if current.version != event.expected_version:
            return False
        if current.entry_seq != event.old_entry_seq:
            return False
        if current.aging_started_at is None:
            return False
        current_aging_start = self._to_calendar_tz(
            current.aging_started_at, "aging_started_at"
        )
        return current_aging_start == event.expected_aging_started_at

    def _to_calendar_tz(self, value: datetime | str, field_name: str) -> datetime:
        return ensure_aware_datetime(value, field_name, to_wib=False).astimezone(
            self._calendar.tz
        )

    def __repr__(self) -> str:
        return (
            f"AgingManager(threshold_minutes={self._threshold_minutes}, "
            f"recorded_events={len(self._history)})"
        )


__all__ = [
    "AgingManager",
    "DEFAULT_AGING_THRESHOLD_MINUTES",
]