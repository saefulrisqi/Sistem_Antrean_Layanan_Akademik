"""Definisi enum kontrak QDEMIC dan aturan domain prioritas serta status.

Modul ini menggunakan ``class ...(str, Enum)`` agar kompatibel penuh dengan
Python 3.10+ (``enum.StrEnum`` baru tersedia mulai Python 3.11) sekaligus
tetap ter-serialisasi sebagai string JSON biasa.
"""

from __future__ import annotations

from enum import Enum
from types import MappingProxyType
from typing import Final, Mapping, TypeVar

E = TypeVar("E", bound=Enum)


def parse_enum(
    enum_cls: type[E],
    value: E | str,
    field_name: str | None = None,
) -> E:
    """Memvalidasi dan mengonversi nilai menjadi anggota ``enum_cls``.

    Validasi bersifat ketat (case-sensitive) agar nilai kontrak yang tidak
    sesuai seperti huruf kecil atau spasi liar langsung terdeteksi.

    Args:
        enum_cls: Kelas enum tujuan.
        value: Instance ``enum_cls`` atau string persis sesuai nilai enum.
        field_name: Nama atribut untuk pesan error yang lebih jelas.

    Returns:
        Anggota ``enum_cls`` yang valid.

    Raises:
        ValueError: Jika tipe data atau nilai tidak termasuk anggota sah.
    """
    if isinstance(value, enum_cls):
        return value

    label = field_name or enum_cls.__name__
    allowed = ", ".join(member.value for member in enum_cls)

    if isinstance(value, Enum) or not isinstance(value, str):
        raise ValueError(
            f"Nilai {label} harus berupa {enum_cls.__name__} atau str "
            f"({allowed}), bukan {type(value).__name__}."
        )

    try:
        return enum_cls(value)
    except ValueError as exc:
        raise ValueError(
            f"Nilai {label} tidak valid: {value!r}. Pilihan sah: {allowed}."
        ) from exc


class TicketStatus(str, Enum):
    """Status siklus hidup tiket QDEMIC sesuai kontrak proyek."""

    WAITING = "WAITING"
    AI_PROCESSING = "AI_PROCESSING"
    AI_RESPONDED = "AI_RESPONDED"
    ESCALATED = "ESCALATED"
    HUMAN_PROCESSING = "HUMAN_PROCESSING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"

    @classmethod
    def from_value(cls, value: TicketStatus | str) -> TicketStatus:
        """Mengonversi dan memvalidasi nilai menjadi ``TicketStatus``."""
        return parse_enum(cls, value, field_name="status")

    @property
    def is_active(self) -> bool:
        """Mengembalikan ``True`` jika status masih memakai satu kuota aktif."""
        return self in ACTIVE_TICKET_STATUSES

    @property
    def is_terminal(self) -> bool:
        """Mengembalikan ``True`` hanya untuk status akhir tanpa transisi keluar.

        Catatan: ``COMPLETED`` bukan status terminal mutlak karena pemilik
        tiket masih dapat membuka kembali (``reopen``) menuju ``ESCALATED``.
        """
        return len(VALID_STATUS_TRANSITIONS[self]) == 0

    def can_transition_to(self, target: TicketStatus | str) -> bool:
        """Memeriksa apakah perpindahan dari status saat ini ke ``target`` sah."""
        target_status = TicketStatus.from_value(target)
        return target_status in VALID_STATUS_TRANSITIONS[self]


class Priority(str, Enum):
    """Tingkat prioritas tiket QDEMIC.

    Jangan membandingkan enum ini menggunakan operator ``<`` bawaan ``str``
    karena urutan alfabet (HIGH < LOW < MEDIUM) keliru. Gunakan properti
    ``.rank`` (1 untuk HIGH, 2 untuk MEDIUM, 3 untuk LOW).
    """

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"

    @classmethod
    def from_value(cls, value: Priority | str) -> Priority:
        """Mengonversi dan memvalidasi nilai menjadi ``Priority``."""
        return parse_enum(cls, value, field_name="priority")

    @property
    def rank(self) -> int:
        """Mengembalikan peringkat numerik (semakin kecil semakin penting)."""
        return PRIORITY_RANKS[self]

    @property
    def ticket_prefix(self) -> str:
        """Mengembalikan awalan huruf nomor tiket untuk prioritas awal."""
        return PRIORITY_PREFIXES[self]

    @property
    def promoted(self) -> Priority:
        """Mengembalikan tingkat prioritas setelah satu kali promosi Aging."""
        return PRIORITY_PROMOTION_MAP[self]

    @property
    def can_promote(self) -> bool:
        """Mengembalikan ``True`` jika prioritas masih dapat dinaikkan Aging."""
        return self.promoted is not self

    @property
    def help_order(self) -> tuple[Priority, ...]:
        """Urutan bantuan lintas tingkat saat antrean utama agen AI kosong."""
        return AGENT_HELP_ORDER[self]


class RoleCode(str, Enum):
    """Peran pengguna manusia dalam sistem QDEMIC."""

    STUDENT = "STUDENT"
    LECTURER = "LECTURER"
    OFFICER = "OFFICER"
    ADMIN = "ADMIN"

    @classmethod
    def from_value(cls, value: RoleCode | str) -> RoleCode:
        """Mengonversi dan memvalidasi nilai menjadi ``RoleCode``."""
        return parse_enum(cls, value, field_name="role_code")

    @property
    def is_applicant(self) -> bool:
        """Mengembalikan ``True`` untuk peran pemohon layanan akademik."""
        return self in APPLICANT_ROLE_CODES


class AIStatus(str, Enum):
    """Status operasional agen AI sesuai kontrak proyek."""

    AVAILABLE = "AVAILABLE"
    BUSY = "BUSY"
    INACTIVE = "INACTIVE"
    ERROR = "ERROR"

    @classmethod
    def from_value(cls, value: AIStatus | str) -> AIStatus:
        """Mengonversi dan memvalidasi nilai menjadi ``AIStatus``."""
        return parse_enum(cls, value, field_name="ai_status")

    @property
    def is_schedulable(self) -> bool:
        """Mengembalikan ``True`` jika status mengizinkan penugasan baru."""
        return self is AIStatus.AVAILABLE


PRIORITY_EXECUTION_ORDER: Final[tuple[Priority, ...]] = (
    Priority.HIGH,
    Priority.MEDIUM,
    Priority.LOW,
)

PRIORITY_RANKS: Final[Mapping[Priority, int]] = MappingProxyType(
    {
        Priority.HIGH: 1,
        Priority.MEDIUM: 2,
        Priority.LOW: 3,
    }
)

PRIORITY_PREFIXES: Final[Mapping[Priority, str]] = MappingProxyType(
    {
        Priority.HIGH: "A",
        Priority.MEDIUM: "B",
        Priority.LOW: "C",
    }
)

PRIORITY_PROMOTION_MAP: Final[Mapping[Priority, Priority]] = MappingProxyType(
    {
        Priority.LOW: Priority.MEDIUM,
        Priority.MEDIUM: Priority.HIGH,
        Priority.HIGH: Priority.HIGH,
    }
)

AGENT_HELP_ORDER: Final[Mapping[Priority, tuple[Priority, ...]]] = MappingProxyType(
    {
        Priority.HIGH: (Priority.MEDIUM, Priority.LOW),
        Priority.MEDIUM: (Priority.HIGH, Priority.LOW),
        Priority.LOW: (Priority.HIGH, Priority.MEDIUM),
    }
)

ACTIVE_TICKET_STATUSES: Final[frozenset[TicketStatus]] = frozenset(
    {
        TicketStatus.WAITING,
        TicketStatus.AI_PROCESSING,
        TicketStatus.AI_RESPONDED,
        TicketStatus.ESCALATED,
        TicketStatus.HUMAN_PROCESSING,
    }
)

INACTIVE_TICKET_STATUSES: Final[frozenset[TicketStatus]] = frozenset(
    {
        TicketStatus.COMPLETED,
        TicketStatus.CANCELLED,
    }
)

APPLICANT_ROLE_CODES: Final[frozenset[RoleCode]] = frozenset(
    {
        RoleCode.STUDENT,
        RoleCode.LECTURER,
    }
)

VALID_STATUS_TRANSITIONS: Final[Mapping[TicketStatus, frozenset[TicketStatus]]] = (
    MappingProxyType(
        {
            TicketStatus.WAITING: frozenset(
                {
                    TicketStatus.WAITING,
                    TicketStatus.AI_PROCESSING,
                    TicketStatus.CANCELLED,
                }
            ),
            TicketStatus.AI_PROCESSING: frozenset(
                {
                    TicketStatus.AI_RESPONDED,
                    TicketStatus.ESCALATED,
                }
            ),
            TicketStatus.AI_RESPONDED: frozenset(
                {
                    TicketStatus.COMPLETED,
                    TicketStatus.ESCALATED,
                }
            ),
            TicketStatus.ESCALATED: frozenset(
                {
                    TicketStatus.HUMAN_PROCESSING,
                }
            ),
            TicketStatus.HUMAN_PROCESSING: frozenset(
                {
                    TicketStatus.HUMAN_PROCESSING,
                    TicketStatus.ESCALATED,
                    TicketStatus.COMPLETED,
                }
            ),
            TicketStatus.COMPLETED: frozenset(
                {
                    TicketStatus.ESCALATED,
                }
            ),
            TicketStatus.CANCELLED: frozenset(),
        }
    )
)

__all__ = [
    "ACTIVE_TICKET_STATUSES",
    "AGENT_HELP_ORDER",
    "AIStatus",
    "APPLICANT_ROLE_CODES",
    "INACTIVE_TICKET_STATUSES",
    "PRIORITY_EXECUTION_ORDER",
    "PRIORITY_PREFIXES",
    "PRIORITY_PROMOTION_MAP",
    "PRIORITY_RANKS",
    "Priority",
    "RoleCode",
    "TicketStatus",
    "VALID_STATUS_TRANSITIONS",
    "parse_enum",
]