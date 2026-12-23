"""Model data kontrak QDEMIC, sentinel antrean kosong, dan validator bersama.

Semua timestamp dinormalisasi menjadi timezone-aware WIB (UTC+07:00)
menggunakan ``datetime.timezone`` bawaan Python Standard Library sehingga
tidak membutuhkan paket eksternal seperti ``tzdata``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import math
from typing import Any, Final, Mapping, TypeAlias

from algorithms.enums import AIStatus, Priority, RoleCode, TicketStatus

Identifier: TypeAlias = str | int

WIB: Final[timezone] = timezone(timedelta(hours=7), name="WIB")


class _EmptySentinel:
    """Singleton sentinel untuk menandakan struktur Queue/Heap kosong."""

    _instance: _EmptySentinel | None = None

    def __new__(cls) -> _EmptySentinel:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "EMPTY"

    def __str__(self) -> str:
        return "EMPTY"

    def __bool__(self) -> bool:
        return False

    def __copy__(self) -> _EmptySentinel:
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> _EmptySentinel:
        return self


EMPTY: Final[_EmptySentinel] = _EmptySentinel()


def validate_identifier(value: Any, field_name: str) -> Identifier:
    """Memvalidasi ID bertipe ``str`` non-kosong atau ``int`` non-negatif.

    Tipe ``bool`` ditolak secara eksplisit karena di Python ``bool`` adalah
    subkelas dari ``int``.
    """
    if isinstance(value, bool):
        raise ValueError(f"Nilai {field_name} tidak boleh bertipe bool.")
    if isinstance(value, int):
        if value < 0:
            raise ValueError(
                f"Nilai {field_name} bertipe int tidak boleh negatif: {value}."
            )
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError(
                f"Nilai {field_name} tidak boleh berupa string kosong."
            )
        return stripped
    raise ValueError(
        f"Nilai {field_name} harus berupa str atau int, "
        f"bukan {type(value).__name__}."
    )


def validate_non_empty_str(value: Any, field_name: str) -> str:
    """Memvalidasi string wajib dan menghapus spasi berlebih di awal/akhir."""
    if not isinstance(value, str):
        raise ValueError(
            f"Nilai {field_name} harus berupa str, bukan {type(value).__name__}."
        )
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"Nilai {field_name} tidak boleh kosong.")
    return stripped


def validate_bool(value: Any, field_name: str) -> bool:
    """Memvalidasi nilai boolean secara ketat."""
    if not isinstance(value, bool):
        raise ValueError(
            f"Nilai {field_name} harus berupa bool, bukan {type(value).__name__}."
        )
    return value


def validate_int(
    value: Any,
    field_name: str,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
) -> int:
    """Memvalidasi integer (bukan ``bool``) beserta batas opsional."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(
            f"Nilai {field_name} harus berupa int, bukan {type(value).__name__}."
        )
    if min_value is not None and value < min_value:
        raise ValueError(
            f"Nilai {field_name} tidak boleh kurang dari {min_value}: {value}."
        )
    if max_value is not None and value > max_value:
        raise ValueError(
            f"Nilai {field_name} tidak boleh lebih dari {max_value}: {value}."
        )
    return value


def validate_positive_number(value: Any, field_name: str) -> int | float:
    """Memvalidasi angka positif terbatas (bukan ``bool``, ``NaN``, atau ``inf``)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Nilai {field_name} harus berupa angka, bukan {type(value).__name__}."
        )
    if not math.isfinite(value) or value <= 0:
        raise ValueError(
            f"Nilai {field_name} harus berupa angka positif terbatas: {value}."
        )
    return value


def parse_iso_datetime(
    value: str,
    field_name: str = "datetime",
    *,
    to_wib: bool = True,
) -> datetime:
    """Mengurai string ISO 8601 timezone-aware dengan dukungan akhiran ``Z``.

    Python 3.10 belum mendukung akhiran ``Z`` pada ``datetime.fromisoformat``,
    sehingga dikonversi menjadi ``+00:00`` sebelum diurai.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Nilai {field_name} harus berupa string ISO 8601 yang tidak kosong."
        )
    raw = value.strip()
    if raw.endswith(("Z", "z")):
        raw = f"{raw[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(
            f"Format ISO 8601 {field_name} tidak valid: {value!r}."
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(
            f"Nilai {field_name} harus menyertakan offset timezone: {value!r}."
        )
    return parsed.astimezone(WIB) if to_wib else parsed


def ensure_aware_datetime(
    value: datetime | str,
    field_name: str = "datetime",
    *,
    to_wib: bool = True,
) -> datetime:
    """Memastikan nilai berupa ``datetime`` timezone-aware (default: WIB)."""
    if isinstance(value, str):
        return parse_iso_datetime(value, field_name, to_wib=to_wib)
    if not isinstance(value, datetime):
        raise ValueError(
            f"Nilai {field_name} harus berupa datetime atau string ISO 8601, "
            f"bukan {type(value).__name__}."
        )
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            f"Nilai {field_name} harus berupa datetime yang timezone-aware."
        )
    return value.astimezone(WIB) if to_wib else value


def format_iso_datetime(
    value: datetime | None,
    *,
    to_wib: bool = True,
) -> str | None:
    """Memformat ``datetime`` timezone-aware ke ISO 8601 atau ``None``."""
    if value is None:
        return None
    return ensure_aware_datetime(value, to_wib=to_wib).isoformat()


@dataclass
class Ticket:
    """Representasi tiket QDEMIC sesuai kontrak 17 atribut standar.

    Atribut opsional internal (``entry_seq``, ``version``, ``program_code``)
    disediakan untuk pengurutan seri FIFO, pencegahan konflik versi, dan
    kecocokan program studi petugas tanpa mengubah struktur JSON bawaan.
    """

    ticket_id: Identifier
    ticket_number: str
    user_id: Identifier
    category_id: Identifier
    service_id: Identifier
    description: str
    initial_priority: Priority
    current_priority: Priority
    status: TicketStatus
    created_at: datetime
    queue_entered_at: datetime | None = None
    aging_started_at: datetime | None = None
    estimated_wait: int | None = None
    assigned_agent: Identifier | None = None
    assigned_officer: Identifier | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    # Atribut internal tambahan (tidak ditampilkan saat include_internal=False).
    entry_seq: int | None = None
    version: int = 1
    program_code: str | None = None

    def __post_init__(self) -> None:
        self.ticket_id = validate_identifier(self.ticket_id, "ticket_id")
        self.ticket_number = validate_non_empty_str(
            self.ticket_number, "ticket_number"
        )
        self.user_id = validate_identifier(self.user_id, "user_id")
        self.category_id = validate_identifier(self.category_id, "category_id")
        self.service_id = validate_identifier(self.service_id, "service_id")
        self.description = validate_non_empty_str(self.description, "description")
        self.initial_priority = Priority.from_value(self.initial_priority)
        self.current_priority = Priority.from_value(self.current_priority)
        self.status = TicketStatus.from_value(self.status)
        self.created_at = ensure_aware_datetime(self.created_at, "created_at")

        if self.queue_entered_at is not None:
            self.queue_entered_at = ensure_aware_datetime(
                self.queue_entered_at, "queue_entered_at"
            )
            if self.queue_entered_at < self.created_at:
                raise ValueError(
                    "Nilai queue_entered_at tidak boleh lebih awal dari created_at."
                )

        if self.aging_started_at is not None:
            self.aging_started_at = ensure_aware_datetime(
                self.aging_started_at, "aging_started_at"
            )
            if self.aging_started_at < self.created_at:
                raise ValueError(
                    "Nilai aging_started_at tidak boleh lebih awal dari created_at."
                )

        if self.estimated_wait is not None:
            self.estimated_wait = validate_int(
                self.estimated_wait, "estimated_wait", min_value=0
            )

        if self.assigned_agent is not None:
            self.assigned_agent = validate_identifier(
                self.assigned_agent, "assigned_agent"
            )

        if self.assigned_officer is not None:
            self.assigned_officer = validate_identifier(
                self.assigned_officer, "assigned_officer"
            )

        if self.started_at is not None:
            self.started_at = ensure_aware_datetime(self.started_at, "started_at")

        if self.completed_at is not None:
            self.completed_at = ensure_aware_datetime(
                self.completed_at, "completed_at"
            )
            if self.started_at is not None and self.completed_at < self.started_at:
                raise ValueError(
                    "Nilai completed_at tidak boleh lebih awal dari started_at."
                )

        if self.entry_seq is not None:
            self.entry_seq = validate_int(self.entry_seq, "entry_seq", min_value=0)

        self.version = validate_int(self.version, "version", min_value=1)

        if self.program_code is not None:
            self.program_code = validate_non_empty_str(
                self.program_code, "program_code"
            )

        if self.status is TicketStatus.WAITING:
            if self.queue_entered_at is None:
                raise ValueError(
                    "Tiket berstatus WAITING wajib memiliki queue_entered_at."
                )
            if self.aging_started_at is None:
                raise ValueError(
                    "Tiket berstatus WAITING wajib memiliki aging_started_at."
                )
            if self.assigned_agent is not None or self.assigned_officer is not None:
                raise ValueError(
                    "Tiket berstatus WAITING tidak boleh memiliki penugasan aktif."
                )

    @property
    def is_active(self) -> bool:
        """Mengembalikan ``True`` jika tiket masih memakai kuota pengajuan."""
        return self.status.is_active

    @property
    def queue_key(self) -> tuple[datetime, int]:
        """Kunci pengurutan FIFO di dalam heap: ``(queue_entered_at, entry_seq)``."""
        if self.queue_entered_at is None:
            raise ValueError(
                f"Tiket {self.ticket_id!r} tidak memiliki queue_entered_at."
            )
        if self.entry_seq is None:
            raise ValueError(
                f"Tiket {self.ticket_id!r} tidak memiliki entry_seq."
            )
        return (self.queue_entered_at, self.entry_seq)

    def copy(self, **changes: Any) -> Ticket:
        """Membuat salinan tiket dengan perubahan opsional yang tervalidasi."""
        return replace(self, **changes)

    def to_dict(self, *, include_internal: bool = False) -> dict[str, Any]:
        """Mengonversi tiket ke dictionary JSON-serializable sesuai kontrak."""
        payload: dict[str, Any] = {
            "ticket_id": self.ticket_id,
            "ticket_number": self.ticket_number,
            "user_id": self.user_id,
            "category_id": self.category_id,
            "service_id": self.service_id,
            "description": self.description,
            "initial_priority": self.initial_priority.value,
            "current_priority": self.current_priority.value,
            "status": self.status.value,
            "created_at": format_iso_datetime(self.created_at),
            "queue_entered_at": format_iso_datetime(self.queue_entered_at),
            "aging_started_at": format_iso_datetime(self.aging_started_at),
            "estimated_wait": self.estimated_wait,
            "assigned_agent": self.assigned_agent,
            "assigned_officer": self.assigned_officer,
            "started_at": format_iso_datetime(self.started_at),
            "completed_at": format_iso_datetime(self.completed_at),
        }
        if include_internal:
            payload["entry_seq"] = self.entry_seq
            payload["version"] = self.version
            payload["program_code"] = self.program_code
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Ticket:
        """Membangun dan memvalidasi ``Ticket`` dari mapping/JSON dictionary."""
        if not isinstance(data, Mapping):
            raise ValueError(
                f"Data tiket harus berupa Mapping, bukan {type(data).__name__}."
            )
        required_fields = (
            "ticket_id",
            "ticket_number",
            "user_id",
            "category_id",
            "service_id",
            "description",
            "initial_priority",
            "current_priority",
            "status",
            "created_at",
        )
        missing = [field for field in required_fields if field not in data]
        if missing:
            raise ValueError(
                f"Atribut wajib tiket tidak lengkap: {', '.join(missing)}."
            )
        return cls(
            ticket_id=data["ticket_id"],
            ticket_number=data["ticket_number"],
            user_id=data["user_id"],
            category_id=data["category_id"],
            service_id=data["service_id"],
            description=data["description"],
            initial_priority=data["initial_priority"],
            current_priority=data["current_priority"],
            status=data["status"],
            created_at=data["created_at"],
            queue_entered_at=data.get("queue_entered_at"),
            aging_started_at=data.get("aging_started_at"),
            estimated_wait=data.get("estimated_wait"),
            assigned_agent=data.get("assigned_agent"),
            assigned_officer=data.get("assigned_officer"),
            started_at=data.get("started_at"),
            completed_at=data.get("completed_at"),
            entry_seq=data.get("entry_seq"),
            version=data.get("version", 1),
            program_code=data.get("program_code"),
        )


@dataclass
class AIAgent:
    """State operasional satu identitas agen AI pada penjadwal multi-server."""

    code: str
    home_priority: Priority
    agent_id: Identifier | None = None
    status: AIStatus = AIStatus.AVAILABLE
    enabled: bool = True
    current_ticket_id: Identifier | None = None
    current_assignment_id: Identifier | None = None
    current_service_id: Identifier | None = None
    busy_since: datetime | None = None

    def __post_init__(self) -> None:
        self.code = validate_non_empty_str(self.code, "code")
        self.home_priority = Priority.from_value(self.home_priority)
        if self.agent_id is not None:
            self.agent_id = validate_identifier(self.agent_id, "agent_id")
        self.status = AIStatus.from_value(self.status)
        self.enabled = validate_bool(self.enabled, "enabled")

        if self.current_ticket_id is not None:
            self.current_ticket_id = validate_identifier(
                self.current_ticket_id, "current_ticket_id"
            )
        if self.current_assignment_id is not None:
            self.current_assignment_id = validate_identifier(
                self.current_assignment_id, "current_assignment_id"
            )
        if self.current_service_id is not None:
            self.current_service_id = validate_identifier(
                self.current_service_id, "current_service_id"
            )
        if self.busy_since is not None:
            self.busy_since = ensure_aware_datetime(self.busy_since, "busy_since")

        if self.status is AIStatus.AVAILABLE and (
            self.current_ticket_id is not None
            or self.current_assignment_id is not None
        ):
            raise ValueError(
                f"Agen AI {self.code!r} berstatus AVAILABLE tidak boleh "
                "memiliki tiket atau penugasan aktif."
            )

    @property
    def is_available_for_dispatch(self) -> bool:
        """Mengembalikan ``True`` jika agen boleh menerima pekerjaan baru."""
        return (
            self.enabled
            and self.status.is_schedulable
            and self.current_ticket_id is None
        )

    def copy(self, **changes: Any) -> AIAgent:
        """Membuat salinan state agen AI dengan perubahan tervalidasi."""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi state agen AI ke dictionary JSON-serializable."""
        return {
            "agent_id": self.agent_id,
            "code": self.code,
            "home_priority": self.home_priority.value,
            "status": self.status.value,
            "enabled": self.enabled,
            "current_ticket_id": self.current_ticket_id,
            "current_assignment_id": self.current_assignment_id,
            "current_service_id": self.current_service_id,
            "busy_since": format_iso_datetime(self.busy_since),
        }


@dataclass
class Officer:
    """Representasi petugas akademik manusia untuk penugasan eskalasi."""

    user_id: Identifier
    program_code: str | None = None
    display_name: str | None = None
    is_active: bool = True
    open_assignment_count: int = 0
    last_assigned_at: datetime | None = None

    def __post_init__(self) -> None:
        self.user_id = validate_identifier(self.user_id, "user_id")
        if self.program_code is not None:
            self.program_code = validate_non_empty_str(
                self.program_code, "program_code"
            )
        if self.display_name is not None:
            self.display_name = validate_non_empty_str(
                self.display_name, "display_name"
            )
        self.is_active = validate_bool(self.is_active, "is_active")
        self.open_assignment_count = validate_int(
            self.open_assignment_count, "open_assignment_count", min_value=0
        )
        if self.last_assigned_at is not None:
            self.last_assigned_at = ensure_aware_datetime(
                self.last_assigned_at, "last_assigned_at"
            )

    def copy(self, **changes: Any) -> Officer:
        """Membuat salinan state petugas dengan perubahan tervalidasi."""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi data petugas ke dictionary JSON-serializable."""
        return {
            "user_id": self.user_id,
            "program_code": self.program_code,
            "display_name": self.display_name,
            "is_active": self.is_active,
            "open_assignment_count": self.open_assignment_count,
            "last_assigned_at": format_iso_datetime(self.last_assigned_at),
        }


@dataclass
class Assignment:
    """Rekaman penugasan tiket ke tepat satu agen AI atau petugas manusia."""

    assignment_id: Identifier
    ticket_id: Identifier
    assigned_at: datetime
    agent_code: str | None = None
    agent_id: Identifier | None = None
    officer_id: Identifier | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    outcome: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        self.assignment_id = validate_identifier(
            self.assignment_id, "assignment_id"
        )
        self.ticket_id = validate_identifier(self.ticket_id, "ticket_id")
        self.assigned_at = ensure_aware_datetime(self.assigned_at, "assigned_at")

        if self.agent_code is not None:
            self.agent_code = validate_non_empty_str(self.agent_code, "agent_code")
        if self.agent_id is not None:
            self.agent_id = validate_identifier(self.agent_id, "agent_id")
        if self.officer_id is not None:
            self.officer_id = validate_identifier(self.officer_id, "officer_id")

        has_agent = self.agent_code is not None or self.agent_id is not None
        has_officer = self.officer_id is not None
        if has_agent == has_officer:
            raise ValueError(
                "Assignment harus mengisi tepat satu jenis pelaksana: "
                "agen AI (agent_code/agent_id) atau petugas manusia (officer_id)."
            )

        if self.started_at is not None:
            self.started_at = ensure_aware_datetime(self.started_at, "started_at")
            if self.started_at < self.assigned_at:
                raise ValueError(
                    "Nilai started_at tidak boleh lebih awal dari assigned_at."
                )

        if self.ended_at is not None:
            self.ended_at = ensure_aware_datetime(self.ended_at, "ended_at")
            if self.ended_at < self.assigned_at:
                raise ValueError(
                    "Nilai ended_at tidak boleh lebih awal dari assigned_at."
                )
            if self.started_at is not None and self.ended_at < self.started_at:
                raise ValueError(
                    "Nilai ended_at tidak boleh lebih awal dari started_at."
                )

        if self.outcome is not None:
            self.outcome = validate_non_empty_str(self.outcome, "outcome")
        if self.reason is not None:
            self.reason = validate_non_empty_str(self.reason, "reason")

    @property
    def is_open(self) -> bool:
        """Mengembalikan ``True`` jika penugasan belum ditutup."""
        return self.ended_at is None

    @property
    def is_ai_assignment(self) -> bool:
        """Mengembalikan ``True`` jika penugasan milik agen AI."""
        return self.officer_id is None

    def copy(self, **changes: Any) -> Assignment:
        """Membuat salinan penugasan dengan perubahan tervalidasi."""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi penugasan ke dictionary JSON-serializable."""
        return {
            "assignment_id": self.assignment_id,
            "ticket_id": self.ticket_id,
            "agent_code": self.agent_code,
            "agent_id": self.agent_id,
            "officer_id": self.officer_id,
            "assigned_at": format_iso_datetime(self.assigned_at),
            "started_at": format_iso_datetime(self.started_at),
            "ended_at": format_iso_datetime(self.ended_at),
            "outcome": self.outcome,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ServiceConfig:
    """Konfigurasi layanan dan Standar Pelayanan Minimal (SPM) per layanan."""

    service_id: Identifier
    category_id: Identifier
    name: str
    default_priority: Priority
    spm_minutes: int | float
    requires_officer: bool = False
    is_active: bool = True
    role_code: RoleCode | None = None
    difficulty: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "service_id", validate_identifier(self.service_id, "service_id")
        )
        object.__setattr__(
            self, "category_id", validate_identifier(self.category_id, "category_id")
        )
        object.__setattr__(self, "name", validate_non_empty_str(self.name, "name"))
        object.__setattr__(
            self, "default_priority", Priority.from_value(self.default_priority)
        )
        object.__setattr__(
            self,
            "spm_minutes",
            validate_positive_number(self.spm_minutes, "spm_minutes"),
        )
        object.__setattr__(
            self,
            "requires_officer",
            validate_bool(self.requires_officer, "requires_officer"),
        )
        object.__setattr__(
            self, "is_active", validate_bool(self.is_active, "is_active")
        )
        if self.role_code is not None:
            object.__setattr__(
                self, "role_code", RoleCode.from_value(self.role_code)
            )
        if self.difficulty is not None:
            object.__setattr__(
                self, "difficulty", validate_non_empty_str(self.difficulty, "difficulty")
            )

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi konfigurasi layanan ke dictionary JSON-serializable."""
        return {
            "service_id": self.service_id,
            "category_id": self.category_id,
            "name": self.name,
            "default_priority": self.default_priority.value,
            "spm_minutes": self.spm_minutes,
            "requires_officer": self.requires_officer,
            "is_active": self.is_active,
            "role_code": self.role_code.value if self.role_code else None,
            "difficulty": self.difficulty,
        }


@dataclass(frozen=True)
class PromotionEvent:
    """Catatan satu peristiwa kenaikan prioritas akibat mekanisme Aging."""

    ticket_id: Identifier
    ticket_number: str
    from_priority: Priority
    to_priority: Priority
    promoted_at: datetime
    old_queue_entered_at: datetime
    new_queue_entered_at: datetime
    old_entry_seq: int
    new_entry_seq: int
    ticket_version: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "ticket_id", validate_identifier(self.ticket_id, "ticket_id")
        )
        object.__setattr__(
            self,
            "ticket_number",
            validate_non_empty_str(self.ticket_number, "ticket_number"),
        )
        from_prio = Priority.from_value(self.from_priority)
        to_prio = Priority.from_value(self.to_priority)
        if to_prio.rank >= from_prio.rank:
            raise ValueError(
                f"Promosi harus menaikkan urgensi prioritas: "
                f"{from_prio.value} -> {to_prio.value}."
            )
        object.__setattr__(self, "from_priority", from_prio)
        object.__setattr__(self, "to_priority", to_prio)
        object.__setattr__(
            self, "promoted_at", ensure_aware_datetime(self.promoted_at, "promoted_at")
        )
        object.__setattr__(
            self,
            "old_queue_entered_at",
            ensure_aware_datetime(self.old_queue_entered_at, "old_queue_entered_at"),
        )
        object.__setattr__(
            self,
            "new_queue_entered_at",
            ensure_aware_datetime(self.new_queue_entered_at, "new_queue_entered_at"),
        )
        object.__setattr__(
            self,
            "old_entry_seq",
            validate_int(self.old_entry_seq, "old_entry_seq", min_value=0),
        )
        object.__setattr__(
            self,
            "new_entry_seq",
            validate_int(self.new_entry_seq, "new_entry_seq", min_value=0),
        )
        object.__setattr__(
            self,
            "ticket_version",
            validate_int(self.ticket_version, "ticket_version", min_value=1),
        )

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi event promosi Aging ke dictionary JSON-serializable."""
        return {
            "ticket_id": self.ticket_id,
            "ticket_number": self.ticket_number,
            "from_priority": self.from_priority.value,
            "to_priority": self.to_priority.value,
            "promoted_at": format_iso_datetime(self.promoted_at),
            "old_queue_entered_at": format_iso_datetime(self.old_queue_entered_at),
            "new_queue_entered_at": format_iso_datetime(self.new_queue_entered_at),
            "old_entry_seq": self.old_entry_seq,
            "new_entry_seq": self.new_entry_seq,
            "ticket_version": self.ticket_version,
        }


@dataclass(frozen=True)
class DispatchProposal:
    """Usulan penugasan tiket-ke-agen dari ``select_next`` tanpa mutasi state."""

    ticket_id: Identifier
    ticket_number: str
    ticket_priority: Priority
    agent_code: str
    agent_home_priority: Priority
    is_cross_priority_help: bool
    queue_entered_at: datetime
    entry_seq: int
    ticket_version: int
    reason: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "ticket_id", validate_identifier(self.ticket_id, "ticket_id")
        )
        object.__setattr__(
            self,
            "ticket_number",
            validate_non_empty_str(self.ticket_number, "ticket_number"),
        )
        object.__setattr__(
            self, "ticket_priority", Priority.from_value(self.ticket_priority)
        )
        object.__setattr__(
            self, "agent_code", validate_non_empty_str(self.agent_code, "agent_code")
        )
        object.__setattr__(
            self,
            "agent_home_priority",
            Priority.from_value(self.agent_home_priority),
        )
        object.__setattr__(
            self,
            "is_cross_priority_help",
            validate_bool(self.is_cross_priority_help, "is_cross_priority_help"),
        )
        object.__setattr__(
            self,
            "queue_entered_at",
            ensure_aware_datetime(self.queue_entered_at, "queue_entered_at"),
        )
        object.__setattr__(
            self, "entry_seq", validate_int(self.entry_seq, "entry_seq", min_value=0)
        )
        object.__setattr__(
            self,
            "ticket_version",
            validate_int(self.ticket_version, "ticket_version", min_value=1),
        )
        object.__setattr__(
            self, "reason", validate_non_empty_str(self.reason, "reason")
        )

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi usulan penugasan ke dictionary JSON-serializable."""
        return {
            "ticket_id": self.ticket_id,
            "ticket_number": self.ticket_number,
            "ticket_priority": self.ticket_priority.value,
            "agent_code": self.agent_code,
            "agent_home_priority": self.agent_home_priority.value,
            "is_cross_priority_help": self.is_cross_priority_help,
            "queue_entered_at": format_iso_datetime(self.queue_entered_at),
            "entry_seq": self.entry_seq,
            "ticket_version": self.ticket_version,
            "reason": self.reason,
        }


__all__ = [
    "AIAgent",
    "Assignment",
    "DispatchProposal",
    "EMPTY",
    "Identifier",
    "Officer",
    "PromotionEvent",
    "ServiceConfig",
    "Ticket",
    "WIB",
    "ensure_aware_datetime",
    "format_iso_datetime",
    "parse_iso_datetime",
    "validate_bool",
    "validate_identifier",
    "validate_int",
    "validate_non_empty_str",
    "validate_positive_number",
]