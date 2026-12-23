"""Mekanisme pembagian tugas petugas akademik manusia untuk QDEMIC.

Modul ini mengelola siklus penugasan eskalasi: penawaran ke petugas aktif
dengan beban terbuka terendah, penerimaan tugas, transfer antarpetugas dengan
pencabutan akses lama, penyelesaian tugas, serta penonaktifan petugas dengan
pengembalian ke ``ESCALATED`` dan alokasi ulang atomik.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any, Final

from algorithms.enums import TicketStatus
from algorithms.models import (
    Assignment,
    Identifier,
    Officer,
    Ticket,
    WIB,
    ensure_aware_datetime,
    validate_bool,
    validate_identifier,
    validate_int,
    validate_non_empty_str,
)

OUTCOME_COMPLETED: Final[str] = "COMPLETED"
OUTCOME_TRANSFERRED: Final[str] = "TRANSFERRED"
OUTCOME_OFFICER_DEACTIVATED: Final[str] = "OFFICER_DEACTIVATED"

_MIN_AWARE_DATETIME: Final[datetime] = datetime.min.replace(tzinfo=WIB)


def _identifier_sort_key(value: Identifier) -> tuple[int, int | str]:
    """Kunci pengurutan deterministik yang aman untuk campuran ``int`` dan ``str``."""
    if isinstance(value, int):
        return (0, value)
    return (1, value)


def _is_valid_lookup_id(value: Any) -> bool:
    """Pemeriksaan aman untuk operasi baca tanpa melempar exception."""
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value >= 0
    if isinstance(value, str):
        return bool(value.strip())
    return False


class OfficerAssignmentError(RuntimeError):
    """Exception domain penugasan petugas dengan kode selaras kontrak API."""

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


@dataclass(frozen=True)
class DeactivationResult:
    """Hasil atomik penonaktifan satu petugas beserta pengalihan ulang tiketnya."""

    deactivated_officer: Officer
    closed_assignments: tuple[Assignment, ...]
    escalated_tickets: tuple[Ticket, ...]
    new_assignments: tuple[Assignment, ...]
    updated_tickets: tuple[Ticket, ...]
    unassigned_ticket_ids: tuple[Identifier, ...]

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi hasil penonaktifan ke dictionary JSON-serializable."""
        return {
            "deactivated_officer": self.deactivated_officer.to_dict(),
            "closed_assignments": [a.to_dict() for a in self.closed_assignments],
            "escalated_tickets": [
                t.to_dict(include_internal=True) for t in self.escalated_tickets
            ],
            "new_assignments": [a.to_dict() for a in self.new_assignments],
            "updated_tickets": [
                t.to_dict(include_internal=True) for t in self.updated_tickets
            ],
            "unassigned_ticket_ids": list(self.unassigned_ticket_ids),
        }


class OfficerAssigner:
    """Pengelola pemilihan dan siklus penugasan petugas akademik manusia.

    Beban kerja efektif setiap petugas dihitung dari beban dasar eksternal
    (``open_assignment_count`` saat pendaftaran/sinkronisasi) ditambah jumlah
    penugasan terbuka yang sedang dikelola oleh instance ini, termasuk
    penawaran ``ESCALATED`` yang belum diterima (``started_at is None``).
    """

    def __init__(
        self,
        officers: Iterable[Officer] | None = None,
        *,
        strict_program_match: bool = True,
        tz: tzinfo = WIB,
        initial_assignment_id: int = 1,
    ) -> None:
        """Membuat pengelola penugasan petugas baru.

        Args:
            officers: Daftar petugas awal opsional.
            strict_program_match: Jika ``True`` (default sesuai spesifikasi),
                tiket yang memiliki ``program_code`` hanya dapat diberikan ke
                petugas aktif dengan ``program_code`` yang sama. Jika ``False``,
                petugas seprodi diprioritaskan terlebih dahulu dan petugas aktif
                lain menjadi cadangan apabila tidak ada kecocokan.
            tz: Timezone untuk normalisasi seluruh timestamp (default: ``WIB``).
            initial_assignment_id: Nilai awal ID penugasan otomatis.

        Raises:
            TypeError: Jika ``officers`` memuat objek selain ``Officer``.
            ValueError: Jika terdapat duplikasi ``user_id`` atau parameter tidak valid.
        """
        self._strict_program_match: bool = validate_bool(
            strict_program_match, "strict_program_match"
        )
        if not isinstance(tz, tzinfo):
            raise ValueError(
                f"Nilai tz harus berupa datetime.tzinfo, bukan {type(tz).__name__}."
            )
        if datetime(2026, 1, 1, tzinfo=tz).utcoffset() is None:
            raise ValueError("Objek tz harus menghasilkan utcoffset yang valid.")
        self._tz: tzinfo = tz
        self._next_assignment_id: int = validate_int(
            initial_assignment_id, "initial_assignment_id", min_value=1
        )

        self._officers: dict[Identifier, Officer] = {}
        self._baseline_loads: dict[Identifier, int] = {}
        self._assignments: dict[Identifier, Assignment] = {}
        self._active_ticket_assignments: dict[Identifier, Identifier] = {}
        self._open_by_officer: dict[Identifier, set[Identifier]] = {}

        if officers is not None:
            if isinstance(officers, (str, bytes)):
                raise ValueError(
                    "Parameter officers tidak boleh berupa string atau bytes."
                )
            for officer in officers:
                self.register_officer(officer)

    @property
    def strict_program_match(self) -> bool:
        """Menunjukkan apakah kecocokan ``program_code`` bersifat wajib."""
        return self._strict_program_match

    @property
    def tz(self) -> tzinfo:
        """Timezone aktif yang dipakai untuk normalisasi waktu penugasan."""
        return self._tz

    def register_officer(self, officer: Officer) -> Officer:
        """Mendaftarkan satu petugas manusia baru ke pengelola penugasan.

        Nilai ``officer.open_assignment_count`` diperlakukan sebagai beban
        dasar eksternal awal sebelum penugasan baru dicatat oleh instance ini.

        Raises:
            TypeError: Jika ``officer`` bukan instance ``Officer``.
            ValueError: Jika ``user_id`` petugas sudah terdaftar.
        """
        if not isinstance(officer, Officer):
            raise TypeError(
                f"officer harus berupa instance Officer, bukan {type(officer).__name__}."
            )
        if officer.user_id in self._officers:
            raise ValueError(
                f"Petugas dengan user_id {officer.user_id!r} sudah terdaftar."
            )

        last_assigned = (
            None
            if officer.last_assigned_at is None
            else self._to_tz(officer.last_assigned_at, "last_assigned_at")
        )
        stored = officer.copy(last_assigned_at=last_assigned)
        self._officers[stored.user_id] = stored
        self._baseline_loads[stored.user_id] = stored.open_assignment_count
        self._open_by_officer[stored.user_id] = set()
        return stored.copy()

    def set_baseline_load(self, officer_id: Identifier, count: int) -> Officer:
        """Memperbarui beban dasar eksternal satu petugas (di luar penugasan terkelola)."""
        uid = validate_identifier(officer_id, "officer_id")
        validated_count = validate_int(count, "count", min_value=0)
        self._require_officer(uid)
        self._baseline_loads[uid] = validated_count
        return self._snapshot_officer(uid)

    def get_officer(self, officer_id: Identifier) -> Officer | None:
        """Mengembalikan salinan state petugas dengan beban efektif terkini."""
        if not _is_valid_lookup_id(officer_id):
            return None
        if officer_id not in self._officers:
            return None
        return self._snapshot_officer(officer_id)

    def list_officers(
        self,
        *,
        only_active: bool = False,
        program_code: str | None = None,
    ) -> list[Officer]:
        """Mengembalikan daftar salinan petugas terurut berdasarkan ``user_id``."""
        validate_bool(only_active, "only_active")
        target_program = (
            None
            if program_code is None
            else validate_non_empty_str(program_code, "program_code")
        )
        ordered_ids = sorted(self._officers, key=_identifier_sort_key)
        result: list[Officer] = []
        for uid in ordered_ids:
            officer = self._officers[uid]
            if only_active and not officer.is_active:
                continue
            if target_program is not None and officer.program_code != target_program:
                continue
            result.append(self._snapshot_officer(uid))
        return result

    def activate_officer(self, officer_id: Identifier) -> Officer:
        """Mengaktifkan kembali petugas agar dapat menerima penawaran tiket baru."""
        uid = validate_identifier(officer_id, "officer_id")
        officer = self._require_officer(uid)
        self._officers[uid] = officer.copy(is_active=True)
        return self._snapshot_officer(uid)

    def select_officer(
        self,
        ticket: Ticket,
        *,
        strict_program_match: bool | None = None,
        exclude_officer_ids: Iterable[Identifier] | None = None,
    ) -> Officer | None:
        """Memilih petugas aktif dengan beban kerja terendah tanpa mutasi ($O(h)$).

        Urutan prioritas pemilihan:
        1. Beban terbuka efektif paling sedikit (termasuk penawaran belum diterima).
        2. ``last_assigned_at`` paling lama (petugas yang belum pernah menerima
           tugas diprioritaskan paling awal).
        3. ``user_id`` terkecil.

        Returns:
            Salinan ``Officer`` terpilih, atau ``None`` jika tidak ada calon aktif.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        strict = self._resolve_strict_flag(strict_program_match)
        excluded: set[Identifier] = set()
        if exclude_officer_ids is not None:
            if isinstance(exclude_officer_ids, (str, bytes)):
                raise ValueError(
                    "exclude_officer_ids tidak boleh berupa string atau bytes."
                )
            for raw_id in exclude_officer_ids:
                excluded.add(validate_identifier(raw_id, "exclude_officer_id"))

        best_exact: Officer | None = None
        best_exact_key: tuple[int, int, datetime, tuple[int, int | str]] | None = None
        best_fallback: Officer | None = None
        best_fallback_key: tuple[int, int, datetime, tuple[int, int | str]] | None = None

        ticket_program = ticket.program_code

        for officer in self._officers.values():
            if not officer.is_active or officer.user_id in excluded:
                continue

            is_exact_match = (
                ticket_program is None or officer.program_code == ticket_program
            )
            key = self._selection_key(officer)

            if is_exact_match:
                if best_exact_key is None or key < best_exact_key:
                    best_exact = officer
                    best_exact_key = key
            elif not strict:
                if best_fallback_key is None or key < best_fallback_key:
                    best_fallback = officer
                    best_fallback_key = key

        chosen = best_exact if best_exact is not None else best_fallback
        return None if chosen is None else self._snapshot_officer(chosen.user_id)

    def assign_officer(
        self,
        ticket: Ticket,
        now: datetime | str,
        *,
        officer_id: Identifier | None = None,
        expected_version: int | None = None,
        assignment_id: Identifier | None = None,
        strict_program_match: bool | None = None,
        reason: str | None = None,
    ) -> tuple[Ticket, Assignment | None]:
        """Menawarkan satu tiket ``ESCALATED`` kepada petugas manusia.

        Jika ``officer_id`` tidak ditentukan dan belum ada petugas aktif yang
        memenuhi syarat, tiket tetap berstatus ``ESCALATED`` tanpa error dan
        metode mengembalikan ``(ticket.copy(), None)``.

        Raises:
            TypeError: Jika ``ticket`` bukan instance ``Ticket``.
            OfficerAssignmentError: Jika status/versi/penugasan tiket tidak sah
                atau ``officer_id`` eksplisit tidak memenuhi syarat.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        now_local = self._to_tz(now, "now")
        strict = self._resolve_strict_flag(strict_program_match)
        if expected_version is not None:
            validate_int(expected_version, "expected_version", min_value=1)
        normalized_reason = (
            None if reason is None else validate_non_empty_str(reason, "reason")
        )

        if ticket.status is not TicketStatus.ESCALATED:
            raise OfficerAssignmentError(
                "INVALID_STATE",
                f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value}, "
                "bukan ESCALATED.",
            )
        if expected_version is not None and ticket.version != expected_version:
            raise OfficerAssignmentError(
                "STALE_VERSION",
                f"Versi tiket {ticket.ticket_id!r} sudah berubah (diharapkan "
                f"{expected_version}, saat ini {ticket.version}).",
            )
        if ticket.assigned_agent is not None:
            raise OfficerAssignmentError(
                "INVALID_STATE",
                f"Tiket {ticket.ticket_id!r} masih ditugaskan ke agen AI "
                f"{ticket.assigned_agent!r}.",
            )
        if (
            ticket.ticket_id in self._active_ticket_assignments
            or ticket.assigned_officer is not None
        ):
            raise OfficerAssignmentError(
                "ALREADY_ASSIGNED",
                f"Tiket {ticket.ticket_id!r} sudah memiliki penugasan petugas aktif.",
            )

        if officer_id is None:
            selected = self.select_officer(ticket, strict_program_match=strict)
            if selected is None:
                return ticket.copy(), None
            target = self._officers[selected.user_id]
        else:
            uid = validate_identifier(officer_id, "officer_id")
            target = self._officers.get(uid)
            if target is None:
                raise OfficerAssignmentError(
                    "OFFICER_NOT_FOUND",
                    f"Petugas dengan user_id {uid!r} tidak terdaftar.",
                )
            if not target.is_active:
                raise OfficerAssignmentError(
                    "OFFICER_UNAVAILABLE",
                    f"Petugas {uid!r} sedang tidak aktif.",
                )
            if (
                strict
                and ticket.program_code is not None
                and target.program_code != ticket.program_code
            ):
                raise OfficerAssignmentError(
                    "PROGRAM_MISMATCH",
                    f"Program studi petugas {uid!r} ({target.program_code!r}) "
                    f"tidak sesuai dengan tiket ({ticket.program_code!r}).",
                )

        resolved_aid, next_aid = self._resolve_assignment_id(assignment_id)
        assignment = Assignment(
            assignment_id=resolved_aid,
            ticket_id=ticket.ticket_id,
            officer_id=target.user_id,
            assigned_at=now_local,
            started_at=None,
            reason=normalized_reason,
        )
        updated_ticket = ticket.copy(
            assigned_officer=target.user_id,
            version=ticket.version + 1,
        )
        updated_last_assigned = (
            now_local
            if target.last_assigned_at is None
            else max(target.last_assigned_at, now_local)
        )

        self._assignments[resolved_aid] = assignment
        self._active_ticket_assignments[ticket.ticket_id] = resolved_aid
        self._open_by_officer[target.user_id].add(resolved_aid)
        self._officers[target.user_id] = target.copy(
            last_assigned_at=updated_last_assigned
        )
        self._next_assignment_id = next_aid
        return updated_ticket.copy(), assignment.copy()

    def assign_pending_tickets(
        self,
        tickets: Iterable[Ticket],
        now: datetime | str,
        *,
        strict_program_match: bool | None = None,
        reason: str | None = None,
    ) -> tuple[list[tuple[Ticket, Assignment]], list[Ticket]]:
        """Menjalankan ``assign_officer`` berurutan untuk tiket ``ESCALATED`` tanpa pelaksana.

        Tiket yang sudah memiliki penugasan terbuka dilewati secara idempoten.
        """
        if isinstance(tickets, (str, bytes)):
            raise ValueError("tickets tidak boleh berupa string atau bytes.")
        now_local = self._to_tz(now, "now")
        strict = self._resolve_strict_flag(strict_program_match)

        assigned: list[tuple[Ticket, Assignment]] = []
        waiting: list[Ticket] = []

        for ticket in tickets:
            if not isinstance(ticket, Ticket):
                raise TypeError(
                    f"Setiap elemen harus berupa Ticket, bukan {type(ticket).__name__}."
                )
            if ticket.status is not TicketStatus.ESCALATED:
                raise OfficerAssignmentError(
                    "INVALID_STATE",
                    f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value}, "
                    "bukan ESCALATED.",
                )
            if (
                ticket.ticket_id in self._active_ticket_assignments
                or ticket.assigned_officer is not None
            ):
                continue

            updated_ticket, assignment = self.assign_officer(
                ticket,
                now_local,
                strict_program_match=strict,
                reason=reason,
            )
            if assignment is None:
                waiting.append(updated_ticket)
            else:
                assigned.append((updated_ticket, assignment))

        return assigned, waiting

    def accept_assignment(
        self,
        ticket: Ticket,
        officer_id: Identifier,
        now: datetime | str,
        *,
        expected_version: int | None = None,
    ) -> tuple[Ticket, Assignment]:
        """Menerima penawaran tiket oleh petugas yang ditunjuk.

        Mengubah status tiket dari ``ESCALATED`` menjadi ``HUMAN_PROCESSING``
        serta mengisi ``started_at`` pada penugasan.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        uid = validate_identifier(officer_id, "officer_id")
        accepted_local = self._to_tz(now, "now")
        if expected_version is not None:
            validate_int(expected_version, "expected_version", min_value=1)

        if ticket.status is not TicketStatus.ESCALATED:
            raise OfficerAssignmentError(
                "INVALID_STATE",
                f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value}, "
                "bukan ESCALATED.",
            )
        if expected_version is not None and ticket.version != expected_version:
            raise OfficerAssignmentError(
                "STALE_VERSION",
                f"Versi tiket {ticket.ticket_id!r} sudah berubah (diharapkan "
                f"{expected_version}, saat ini {ticket.version}).",
            )

        assignment = self._require_open_officer_assignment(ticket, uid)
        if assignment.started_at is not None:
            raise OfficerAssignmentError(
                "INVALID_STATE",
                f"Penugasan {assignment.assignment_id!r} sudah diterima sebelumnya.",
            )

        officer = self._officers.get(uid)
        if officer is None or not officer.is_active:
            raise OfficerAssignmentError(
                "OFFICER_UNAVAILABLE",
                f"Petugas {uid!r} sedang tidak aktif dan tidak dapat menerima tugas.",
            )
        if accepted_local < assignment.assigned_at:
            raise ValueError(
                "Waktu penerimaan tidak boleh lebih awal dari assigned_at."
            )

        updated_assignment = assignment.copy(started_at=accepted_local)
        updated_ticket = ticket.copy(
            status=TicketStatus.HUMAN_PROCESSING,
            started_at=ticket.started_at or accepted_local,
            version=ticket.version + 1,
        )
        self._assignments[assignment.assignment_id] = updated_assignment
        return updated_ticket.copy(), updated_assignment.copy()

    def transfer_officer(
        self,
        ticket: Ticket,
        from_officer_id: Identifier,
        to_officer_id: Identifier,
        now: datetime | str,
        *,
        reason: str,
        expected_version: int | None = None,
        assignment_id: Identifier | None = None,
        strict_program_match: bool | None = None,
    ) -> tuple[Ticket, Assignment, Assignment]:
        """Memindahkan tanggung jawab tiket ``HUMAN_PROCESSING`` ke petugas lain.

        Penugasan petugas lama ditutup (mencabut akses detail) dan penugasan
        baru langsung dimulai untuk petugas penerima dalam satu langkah atomik.

        Returns:
            Tuple ``(updated_ticket, closed_assignment, new_assignment)``.
        """
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        from_uid = validate_identifier(from_officer_id, "from_officer_id")
        to_uid = validate_identifier(to_officer_id, "to_officer_id")
        transfer_reason = validate_non_empty_str(reason, "reason")
        transfer_local = self._to_tz(now, "now")
        strict = self._resolve_strict_flag(strict_program_match)
        if expected_version is not None:
            validate_int(expected_version, "expected_version", min_value=1)

        if ticket.status is not TicketStatus.HUMAN_PROCESSING:
            raise OfficerAssignmentError(
                "INVALID_STATE",
                f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value}, "
                "bukan HUMAN_PROCESSING.",
            )
        if expected_version is not None and ticket.version != expected_version:
            raise OfficerAssignmentError(
                "STALE_VERSION",
                f"Versi tiket {ticket.ticket_id!r} sudah berubah (diharapkan "
                f"{expected_version}, saat ini {ticket.version}).",
            )
        if from_uid == to_uid:
            raise OfficerAssignmentError(
                "SAME_OFFICER",
                "Petugas tujuan transfer harus berbeda dari petugas saat ini.",
            )

        current_assignment = self._require_open_officer_assignment(ticket, from_uid)
        target_officer = self._officers.get(to_uid)
        if target_officer is None:
            raise OfficerAssignmentError(
                "OFFICER_NOT_FOUND",
                f"Petugas tujuan {to_uid!r} tidak terdaftar.",
            )
        if not target_officer.is_active:
            raise OfficerAssignmentError(
                "OFFICER_UNAVAILABLE",
                f"Petugas tujuan {to_uid!r} sedang tidak aktif.",
            )
        if (
            strict
            and ticket.program_code is not None
            and target_officer.program_code != ticket.program_code
        ):
            raise OfficerAssignmentError(
                "PROGRAM_MISMATCH",
                f"Program studi petugas tujuan {to_uid!r} "
                f"({target_officer.program_code!r}) tidak sesuai dengan tiket "
                f"({ticket.program_code!r}).",
            )

        self._validate_close_time(current_assignment, transfer_local, ticket=None)
        new_aid, next_aid = self._resolve_assignment_id(assignment_id)

        closed_assignment = current_assignment.copy(
            ended_at=transfer_local,
            outcome=OUTCOME_TRANSFERRED,
            reason=transfer_reason,
        )
        new_assignment = Assignment(
            assignment_id=new_aid,
            ticket_id=ticket.ticket_id,
            officer_id=to_uid,
            assigned_at=transfer_local,
            started_at=transfer_local,
            reason=transfer_reason,
        )
        updated_ticket = ticket.copy(
            assigned_officer=to_uid,
            started_at=ticket.started_at or transfer_local,
            version=ticket.version + 1,
        )
        updated_last_assigned = (
            transfer_local
            if target_officer.last_assigned_at is None
            else max(target_officer.last_assigned_at, transfer_local)
        )

        self._assignments[current_assignment.assignment_id] = closed_assignment
        self._open_by_officer[from_uid].discard(current_assignment.assignment_id)
        self._assignments[new_aid] = new_assignment
        self._open_by_officer[to_uid].add(new_aid)
        self._active_ticket_assignments[ticket.ticket_id] = new_aid
        self._officers[to_uid] = target_officer.copy(
            last_assigned_at=updated_last_assigned
        )
        self._next_assignment_id = next_aid

        return (
            updated_ticket.copy(),
            closed_assignment.copy(),
            new_assignment.copy(),
        )

    def complete_assignment(
        self,
        ticket: Ticket,
        officer_id: Identifier,
        now: datetime | str,
        *,
        summary: str | None = None,
        expected_version: int | None = None,
    ) -> tuple[Ticket, Assignment]:
        """Menyelesaikan tiket ``HUMAN_PROCESSING`` oleh penanggung jawab aktif."""
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"ticket harus berupa instance Ticket, bukan {type(ticket).__name__}."
            )
        uid = validate_identifier(officer_id, "officer_id")
        ended_local = self._to_tz(now, "now")
        normalized_summary = (
            None if summary is None else validate_non_empty_str(summary, "summary")
        )
        if expected_version is not None:
            validate_int(expected_version, "expected_version", min_value=1)

        if ticket.status is not TicketStatus.HUMAN_PROCESSING:
            raise OfficerAssignmentError(
                "INVALID_STATE",
                f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value}, "
                "bukan HUMAN_PROCESSING.",
            )
        if expected_version is not None and ticket.version != expected_version:
            raise OfficerAssignmentError(
                "STALE_VERSION",
                f"Versi tiket {ticket.ticket_id!r} sudah berubah (diharapkan "
                f"{expected_version}, saat ini {ticket.version}).",
            )

        assignment = self._require_open_officer_assignment(ticket, uid)
        self._validate_close_time(assignment, ended_local, ticket=ticket)

        closed_assignment = assignment.copy(
            ended_at=ended_local,
            outcome=OUTCOME_COMPLETED,
            reason=normalized_summary,
        )
        updated_ticket = ticket.copy(
            status=TicketStatus.COMPLETED,
            assigned_officer=None,
            completed_at=ended_local,
            version=ticket.version + 1,
        )

        self._assignments[assignment.assignment_id] = closed_assignment
        self._active_ticket_assignments.pop(ticket.ticket_id, None)
        self._open_by_officer[uid].discard(assignment.assignment_id)
        return updated_ticket.copy(), closed_assignment.copy()

    def deactivate_officer(
        self,
        officer_id: Identifier,
        tickets: Mapping[Identifier, Ticket] | Iterable[Ticket],
        now: datetime | str,
        *,
        reason: str = "Petugas dinonaktifkan oleh administrator.",
        reassign: bool = True,
        strict_program_match: bool | None = None,
        clear_baseline_load: bool = True,
    ) -> DeactivationResult:
        """Menonaktifkan petugas dan mengalihkan seluruh tugas terbukanya secara atomik.

        Seluruh penawaran maupun pekerjaan aktif petugas ditutup (mencabut
        akses lama), dikembalikan ke ``ESCALATED`` dengan ``version`` naik, lalu
        bila ``reassign=True`` ditawarkan ulang kepada petugas pengganti aktif
        menurut urutan ``(assigned_at, assignment_id)``.
        """
        uid = validate_identifier(officer_id, "officer_id")
        normalized_reason = validate_non_empty_str(reason, "reason")
        validate_bool(reassign, "reassign")
        validate_bool(clear_baseline_load, "clear_baseline_load")
        strict = self._resolve_strict_flag(strict_program_match)
        now_local = self._to_tz(now, "now")

        officer = self._require_officer(uid)
        ticket_map = self._index_tickets(tickets)

        open_assignments = sorted(
            (self._assignments[aid] for aid in self._open_by_officer[uid]),
            key=lambda a: (a.assigned_at, _identifier_sort_key(a.assignment_id)),
        )

        # Validasi menyeluruh sebelum memutasi state apa pun.
        paired: list[tuple[Assignment, Ticket]] = []
        for assignment in open_assignments:
            ticket = ticket_map.get(assignment.ticket_id)
            if ticket is None:
                raise OfficerAssignmentError(
                    "MISSING_TICKET",
                    f"Tiket {assignment.ticket_id!r} milik penugasan terbuka "
                    f"{assignment.assignment_id!r} tidak disertakan.",
                )
            if ticket.status not in (
                TicketStatus.ESCALATED,
                TicketStatus.HUMAN_PROCESSING,
            ):
                raise OfficerAssignmentError(
                    "INVALID_STATE",
                    f"Tiket {ticket.ticket_id!r} berstatus {ticket.status.value} "
                    "dan tidak dapat dikembalikan ke ESCALATED.",
                )
            if ticket.assigned_officer != uid:
                raise OfficerAssignmentError(
                    "OFFICER_MISMATCH",
                    f"Tiket {ticket.ticket_id!r} tercatat pada petugas "
                    f"{ticket.assigned_officer!r}, bukan {uid!r}.",
                )
            self._validate_close_time(assignment, now_local, ticket=None)
            paired.append((assignment, ticket))

        # Mutasi penonaktifan petugas.
        self._officers[uid] = officer.copy(is_active=False)
        if clear_baseline_load:
            self._baseline_loads[uid] = 0

        closed_assignments: list[Assignment] = []
        escalated_tickets: list[Ticket] = []

        for assignment, ticket in paired:
            closed = assignment.copy(
                ended_at=now_local,
                outcome=OUTCOME_OFFICER_DEACTIVATED,
                reason=normalized_reason,
            )
            reverted = ticket.copy(
                status=TicketStatus.ESCALATED,
                assigned_officer=None,
                version=ticket.version + 1,
            )
            self._assignments[assignment.assignment_id] = closed
            self._active_ticket_assignments.pop(ticket.ticket_id, None)
            self._open_by_officer[uid].discard(assignment.assignment_id)
            closed_assignments.append(closed.copy())
            escalated_tickets.append(reverted.copy())

        new_assignments: list[Assignment] = []
        updated_tickets: list[Ticket] = []
        unassigned_ids: list[Identifier] = []

        for escalated in escalated_tickets:
            if reassign:
                reassigned_ticket, new_asg = self.assign_officer(
                    escalated,
                    now_local,
                    strict_program_match=strict,
                    reason=f"Pengalihan otomatis: {normalized_reason}",
                )
                updated_tickets.append(reassigned_ticket)
                if new_asg is None:
                    unassigned_ids.append(reassigned_ticket.ticket_id)
                else:
                    new_assignments.append(new_asg)
            else:
                updated_tickets.append(escalated)
                unassigned_ids.append(escalated.ticket_id)

        return DeactivationResult(
            deactivated_officer=self._snapshot_officer(uid),
            closed_assignments=tuple(closed_assignments),
            escalated_tickets=tuple(escalated_tickets),
            new_assignments=tuple(new_assignments),
            updated_tickets=tuple(updated_tickets),
            unassigned_ticket_ids=tuple(unassigned_ids),
        )

    def can_officer_access_ticket(
        self,
        officer_id: Identifier,
        ticket_id: Identifier,
    ) -> bool:
        """Mengembalikan ``True`` hanya jika petugas memegang penugasan terbuka tiket."""
        if not _is_valid_lookup_id(officer_id) or not _is_valid_lookup_id(ticket_id):
            return False
        aid = self._active_ticket_assignments.get(ticket_id)
        if aid is None:
            return False
        assignment = self._assignments.get(aid)
        return (
            assignment is not None
            and assignment.is_open
            and assignment.officer_id == officer_id
        )

    def get_open_assignment_for_ticket(
        self,
        ticket_id: Identifier,
    ) -> Assignment | None:
        """Mengembalikan salinan penugasan terbuka satu tiket, atau ``None``."""
        if not _is_valid_lookup_id(ticket_id):
            return None
        aid = self._active_ticket_assignments.get(ticket_id)
        if aid is None:
            return None
        assignment = self._assignments.get(aid)
        if assignment is None or not assignment.is_open:
            return None
        return assignment.copy()

    def get_open_assignments(
        self,
        officer_id: Identifier | None = None,
    ) -> list[Assignment]:
        """Mengembalikan seluruh penugasan terbuka (opsional difilter per petugas)."""
        if officer_id is not None:
            uid = validate_identifier(officer_id, "officer_id")
            if uid not in self._open_by_officer:
                return []
            assignments = [
                self._assignments[aid].copy()
                for aid in self._open_by_officer[uid]
                if self._assignments[aid].is_open
            ]
        else:
            assignments = [
                assignment.copy()
                for assignment in self._assignments.values()
                if assignment.is_open
            ]
        assignments.sort(
            key=lambda a: (a.assigned_at, _identifier_sort_key(a.assignment_id))
        )
        return assignments

    def get_assignment(self, assignment_id: Identifier) -> Assignment | None:
        """Mengembalikan salinan satu rekaman penugasan berdasarkan ID."""
        if not _is_valid_lookup_id(assignment_id):
            return None
        assignment = self._assignments.get(assignment_id)
        return None if assignment is None else assignment.copy()

    def list_assignments(
        self,
        *,
        ticket_id: Identifier | None = None,
    ) -> list[Assignment]:
        """Mengembalikan seluruh riwayat penugasan (opsional difilter per tiket)."""
        if ticket_id is not None:
            tid = validate_identifier(ticket_id, "ticket_id")
            items = [
                a.copy() for a in self._assignments.values() if a.ticket_id == tid
            ]
        else:
            items = [a.copy() for a in self._assignments.values()]
        items.sort(
            key=lambda a: (a.assigned_at, _identifier_sort_key(a.assignment_id))
        )
        return items

    def get_workload_summary(self) -> dict[str, Any]:
        """Mengembalikan ringkasan beban seluruh petugas untuk audit dan visualisasi."""
        officers_data = []
        active_count = 0
        total_open = 0
        for uid in sorted(self._officers, key=_identifier_sort_key):
            snap = self._snapshot_officer(uid)
            if snap.is_active:
                active_count += 1
            total_open += snap.open_assignment_count
            officers_data.append(
                {
                    **snap.to_dict(),
                    "baseline_load": self._baseline_loads[uid],
                    "managed_open_count": len(self._open_by_officer[uid]),
                }
            )
        return {
            "strict_program_match": self._strict_program_match,
            "total_officers": len(self._officers),
            "active_officers": active_count,
            "total_open_load": total_open,
            "managed_open_assignments": len(self._active_ticket_assignments),
            "officers": officers_data,
        }

    def validate_invariants(self) -> bool:
        """Memvalidasi konsistensi penugasan terbuka, indeks petugas, dan tiket."""
        if set(self._officers) != set(self._baseline_loads):
            return False
        if set(self._officers) != set(self._open_by_officer):
            return False
        if any(load < 0 for load in self._baseline_loads.values()):
            return False

        actual_open_ids: set[Identifier] = set()
        seen_tickets: set[Identifier] = set()

        for aid, assignment in self._assignments.items():
            if assignment.is_ai_assignment or assignment.officer_id is None:
                return False
            if assignment.is_open:
                if assignment.ticket_id in seen_tickets:
                    return False
                seen_tickets.add(assignment.ticket_id)
                if assignment.officer_id not in self._officers:
                    return False
                if (
                    self._active_ticket_assignments.get(assignment.ticket_id) != aid
                ):
                    return False
                if aid not in self._open_by_officer[assignment.officer_id]:
                    return False
                actual_open_ids.add(aid)

        if len(self._active_ticket_assignments) != len(actual_open_ids):
            return False
        mapped_open = sum(len(aids) for aids in self._open_by_officer.values())
        return mapped_open == len(actual_open_ids)

    def _effective_load(self, officer_id: Identifier) -> int:
        return self._baseline_loads[officer_id] + len(self._open_by_officer[officer_id])

    def _snapshot_officer(self, officer_id: Identifier) -> Officer:
        officer = self._officers[officer_id]
        return officer.copy(open_assignment_count=self._effective_load(officer_id))

    def _selection_key(
        self,
        officer: Officer,
    ) -> tuple[int, int, datetime, tuple[int, int | str]]:
        last_assigned = officer.last_assigned_at
        return (
            self._effective_load(officer.user_id),
            0 if last_assigned is None else 1,
            _MIN_AWARE_DATETIME if last_assigned is None else last_assigned,
            _identifier_sort_key(officer.user_id),
        )

    def _require_officer(self, officer_id: Identifier) -> Officer:
        officer = self._officers.get(officer_id)
        if officer is None:
            raise KeyError(f"Petugas dengan user_id {officer_id!r} tidak ditemukan.")
        return officer

    def _require_open_officer_assignment(
        self,
        ticket: Ticket,
        officer_id: Identifier,
    ) -> Assignment:
        aid = self._active_ticket_assignments.get(ticket.ticket_id)
        if aid is None:
            raise OfficerAssignmentError(
                "NOT_FOUND",
                f"Tiket {ticket.ticket_id!r} tidak memiliki penugasan petugas terbuka.",
            )
        assignment = self._assignments[aid]
        if assignment.officer_id != officer_id or ticket.assigned_officer != officer_id:
            raise OfficerAssignmentError(
                "FORBIDDEN",
                f"Petugas {officer_id!r} bukan penanggung jawab aktif untuk tiket "
                f"{ticket.ticket_id!r}.",
            )
        return assignment

    def _resolve_strict_flag(self, override: bool | None) -> bool:
        if override is None:
            return self._strict_program_match
        return validate_bool(override, "strict_program_match")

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
            raise OfficerAssignmentError(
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
    def _validate_close_time(
        assignment: Assignment,
        ended_local: datetime,
        *,
        ticket: Ticket | None,
    ) -> None:
        if ended_local < assignment.assigned_at:
            raise ValueError(
                "Waktu penutupan tidak boleh lebih awal dari assigned_at."
            )
        if assignment.started_at is not None and ended_local < assignment.started_at:
            raise ValueError(
                "Waktu penutupan tidak boleh lebih awal dari started_at penugasan."
            )
        if (
            ticket is not None
            and ticket.started_at is not None
            and ended_local < ticket.started_at
        ):
            raise ValueError(
                "Waktu penyelesaian tidak boleh lebih awal dari started_at tiket."
            )

    @staticmethod
    def _index_tickets(
        tickets: Mapping[Identifier, Ticket] | Iterable[Ticket],
    ) -> dict[Identifier, Ticket]:
        if isinstance(tickets, (str, bytes)):
            raise ValueError("Parameter tickets tidak boleh berupa string atau bytes.")
        iterable = tickets.values() if isinstance(tickets, Mapping) else tickets
        indexed: dict[Identifier, Ticket] = {}
        for ticket in iterable:
            if not isinstance(ticket, Ticket):
                raise TypeError(
                    f"Setiap elemen tickets harus berupa Ticket, "
                    f"bukan {type(ticket).__name__}."
                )
            if ticket.ticket_id in indexed:
                raise ValueError(
                    f"Duplikasi ticket_id dalam input tickets: {ticket.ticket_id!r}."
                )
            indexed[ticket.ticket_id] = ticket
        return indexed

    def _to_tz(self, value: datetime | str, field_name: str) -> datetime:
        return ensure_aware_datetime(value, field_name, to_wib=False).astimezone(
            self._tz
        )

    def __repr__(self) -> str:
        active = sum(1 for o in self._officers.values() if o.is_active)
        return (
            f"OfficerAssigner(officers={len(self._officers)}, active={active}, "
            f"open_assignments={len(self._active_ticket_assignments)})"
        )


__all__ = [
    "DeactivationResult",
    "OUTCOME_COMPLETED",
    "OUTCOME_OFFICER_DEACTIVATED",
    "OUTCOME_TRANSFERRED",
    "OfficerAssigner",
    "OfficerAssignmentError",
]