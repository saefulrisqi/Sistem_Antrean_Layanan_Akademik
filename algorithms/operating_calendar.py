"""Kalender jam operasional timezone-aware (WIB UTC+07:00) untuk QDEMIC.

Modul ini memodelkan jadwal mingguan, multi-interval (jeda istirahat),
override tanggal khusus, dan hari libur menggunakan interval setengah terbuka
``[opens_at, closes_at)``. Seluruh perhitungan internal memakai ``timedelta``
eksak agar tidak terjadi galat pembulatan floating point pada batas ambang.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
import math
from typing import Any, Final

from algorithms.models import (
    WIB,
    ensure_aware_datetime,
    validate_bool,
    validate_int,
)

_REF_DATE: Final[date] = date(2000, 1, 1)
_DEFAULT_MAX_SEARCH_DAYS: Final[int] = 3660  # 10 tahun kalender.


def _validate_timezone(tz: Any) -> tzinfo:
    """Memvalidasi objek ``tzinfo`` dengan offset yang terdefinisi."""
    if not isinstance(tz, tzinfo):
        raise ValueError(
            f"Nilai tz harus berupa datetime.tzinfo, bukan {type(tz).__name__}."
        )
    if datetime(2026, 1, 1, tzinfo=tz).utcoffset() is None:
        raise ValueError("Objek tz harus menghasilkan utcoffset yang valid.")
    return tz


def _validate_weekday(weekday: Any) -> int:
    """Memvalidasi indeks hari mingguan Python (0=Senin .. 6=Minggu)."""
    return validate_int(weekday, "weekday", min_value=0, max_value=6)


def parse_date(value: date | str, field_name: str = "date") -> date:
    """Memvalidasi objek ``date`` (bukan ``datetime``) atau string ``YYYY-MM-DD``."""
    if isinstance(value, datetime):
        raise ValueError(
            f"Nilai {field_name} harus berupa date, bukan datetime."
        )
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Nilai {field_name} harus berupa date atau string ISO YYYY-MM-DD."
        )
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(
            f"Format tanggal {field_name} tidak valid: {value!r}."
        ) from exc


def parse_time(value: time | str, field_name: str = "time") -> time:
    """Memvalidasi objek ``time`` naive (tanpa tzinfo) atau string ``HH:MM[:SS]``."""
    if isinstance(value, time):
        if value.tzinfo is not None:
            raise ValueError(
                f"Nilai {field_name} tidak boleh menyertakan tzinfo; "
                "timezone dikelola pada tingkat OperatingCalendar."
            )
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Nilai {field_name} harus berupa time atau string ISO HH:MM[:SS]."
        )
    try:
        parsed = time.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(
            f"Format waktu {field_name} tidak valid: {value!r}."
        ) from exc
    if parsed.tzinfo is not None:
        raise ValueError(
            f"Nilai {field_name} tidak boleh menyertakan offset timezone: {value!r}."
        )
    return parsed


def _validate_non_negative_minutes(value: Any, field_name: str = "minutes") -> timedelta:
    """Mengonversi menit non-negatif terbatas menjadi ``timedelta``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Nilai {field_name} harus berupa angka, bukan {type(value).__name__}."
        )
    if not math.isfinite(value) or value < 0:
        raise ValueError(
            f"Nilai {field_name} harus berupa angka non-negatif terbatas: {value}."
        )
    return timedelta(minutes=value)


@dataclass(frozen=True)
class TimeInterval:
    """Satu interval jam buka setengah terbuka ``[opens_at, closes_at)``."""

    opens_at: time
    closes_at: time

    def __post_init__(self) -> None:
        open_t = parse_time(self.opens_at, "opens_at")
        close_t = parse_time(self.closes_at, "closes_at")
        if close_t <= open_t:
            raise ValueError(
                f"closes_at ({close_t.isoformat()}) harus lebih akhir dari "
                f"opens_at ({open_t.isoformat()})."
            )
        object.__setattr__(self, "opens_at", open_t)
        object.__setattr__(self, "closes_at", close_t)

    @property
    def duration(self) -> timedelta:
        """Durasi eksak interval dalam bentuk ``timedelta``."""
        return datetime.combine(_REF_DATE, self.closes_at) - datetime.combine(
            _REF_DATE, self.opens_at
        )

    def contains(self, value: time) -> bool:
        """Mengembalikan ``True`` jika ``opens_at <= value < closes_at``."""
        return self.opens_at <= value < self.closes_at

    def to_dict(self) -> dict[str, str]:
        """Mengonversi interval ke dictionary JSON-serializable."""
        return {
            "opens_at": self.opens_at.isoformat(),
            "closes_at": self.closes_at.isoformat(),
        }


def _normalize_intervals(intervals: Iterable[TimeInterval]) -> tuple[TimeInterval, ...]:
    """Memvalidasi, mengurutkan, menolak tumpukan, dan menggabung interval bersentuhan."""
    if isinstance(intervals, (str, bytes)):
        raise ValueError(
            "Daftar interval jam operasional tidak boleh berupa string atau bytes."
        )

    items: list[TimeInterval] = []
    for item in intervals:
        if not isinstance(item, TimeInterval):
            raise TypeError(
                "Setiap interval harus berupa instance TimeInterval, "
                f"bukan {type(item).__name__}."
            )
        items.append(item)

    if not items:
        return ()

    items.sort(key=lambda iv: (iv.opens_at, iv.closes_at))
    merged: list[TimeInterval] = [items[0]]
    for current in items[1:]:
        previous = merged[-1]
        if current.opens_at < previous.closes_at:
            raise ValueError(
                "Interval jam operasional tidak boleh bertumpuk: "
                f"{previous.opens_at.isoformat()}-{previous.closes_at.isoformat()} "
                f"dengan {current.opens_at.isoformat()}-{current.closes_at.isoformat()}."
            )
        if current.opens_at == previous.closes_at:
            merged[-1] = TimeInterval(
                opens_at=previous.opens_at,
                closes_at=current.closes_at,
            )
        else:
            merged.append(current)
    return tuple(merged)


def _sum_intervals_duration(intervals: tuple[TimeInterval, ...]) -> timedelta:
    """Menjumlahkan total durasi kerja dari sekumpulan interval satu hari."""
    total = timedelta(0)
    for interval in intervals:
        total += interval.duration
    return total


class OperatingCalendar:
    """Kalender kerja operasional dengan jadwal mingguan, override, dan libur.

    Jadwal tidak di-hardcode di dalam konstruktor agar data demo tidak pernah
    bocor ke logika produksi. Gunakan parameter ``weekly_schedule``,
    ``date_overrides``, ``holidays``, atau ``from_operational_hours_records()``.
    """

    def __init__(
        self,
        weekly_schedule: Mapping[int, Iterable[TimeInterval]] | None = None,
        *,
        date_overrides: Mapping[date | str, Iterable[TimeInterval]] | None = None,
        holidays: Iterable[date | str] | None = None,
        tz: tzinfo = WIB,
        max_search_days: int = _DEFAULT_MAX_SEARCH_DAYS,
    ) -> None:
        """Membuat kalender operasional baru.

        Args:
            weekly_schedule: Pemetaan ``weekday`` (0=Senin .. 6=Minggu) ke
                interval buka hari tersebut. Hari yang tidak dicantumkan atau
                kosong dianggap tutup.
            date_overrides: Pemetaan tanggal khusus ke interval buka pengganti
                jadwal mingguan. Tuple/list kosong menandakan tanggal libur.
            holidays: Kumpulan tanggal libur tambahan (ekuivalen override kosong).
            tz: Timezone kalender (default: ``WIB``, UTC+07:00).
            max_search_days: Batas pencarian hari ke depan untuk mencegah loop
                tak berujung pada jadwal yang seluruhnya tertutup.

        Raises:
            TypeError: Jika tipe koleksi atau elemen interval tidak sesuai.
            ValueError: Jika ada interval bertumpuk, weekday di luar ``0..6``,
                atau konflik antara ``holidays`` dan ``date_overrides``.
        """
        self._tz: tzinfo = _validate_timezone(tz)
        self._max_search_days: int = validate_int(
            max_search_days, "max_search_days", min_value=1
        )
        self._weekly_schedule: dict[int, tuple[TimeInterval, ...]] = {}
        self._date_overrides: dict[date, tuple[TimeInterval, ...]] = {}

        if weekly_schedule is not None:
            if not isinstance(weekly_schedule, Mapping):
                raise TypeError(
                    "weekly_schedule harus berupa Mapping atau None, "
                    f"bukan {type(weekly_schedule).__name__}."
                )
            for weekday, intervals in weekly_schedule.items():
                valid_day = _validate_weekday(weekday)
                normalized = _normalize_intervals(intervals)
                if normalized:
                    self._weekly_schedule[valid_day] = normalized

        if date_overrides is not None:
            if not isinstance(date_overrides, Mapping):
                raise TypeError(
                    "date_overrides harus berupa Mapping atau None, "
                    f"bukan {type(date_overrides).__name__}."
                )
            for raw_date, intervals in date_overrides.items():
                valid_date = parse_date(raw_date, "specific_date")
                normalized = _normalize_intervals(intervals)
                self._date_overrides[valid_date] = normalized

        if holidays is not None:
            if isinstance(holidays, (str, bytes)):
                raise ValueError(
                    "Parameter holidays tidak boleh berupa string atau bytes; "
                    "gunakan list/set tanggal."
                )
            for raw_holiday in holidays:
                holiday_date = parse_date(raw_holiday, "holiday")
                existing = self._date_overrides.get(holiday_date)
                if existing:
                    raise ValueError(
                        f"Konflik jadwal pada tanggal {holiday_date.isoformat()}: "
                        "terdaftar sebagai hari libur sekaligus override buka."
                    )
                self._date_overrides[holiday_date] = ()

    @classmethod
    def from_operational_hours_records(
        cls,
        records: Iterable[Mapping[str, Any]],
        *,
        tz: tzinfo = WIB,
        max_search_days: int = _DEFAULT_MAX_SEARCH_DAYS,
    ) -> OperatingCalendar:
        """Membangun kalender dari baris tabel ``operational_hours`` sesuai ERD.

        Setiap baris wajib memiliki tepat satu dari ``weekday`` atau
        ``specific_date``. Baris dengan ``is_closed=True`` tidak boleh mengisi
        ``opens_at`` maupun ``closes_at``, serta tidak boleh berkonflik dengan
        baris buka pada hari/tanggal yang sama.
        """
        if isinstance(records, (str, bytes)):
            raise ValueError("records tidak boleh berupa string atau bytes.")

        weekly_open: dict[int, list[TimeInterval]] = {}
        weekly_closed: set[int] = set()
        override_open: dict[date, list[TimeInterval]] = {}
        override_closed: set[date] = set()

        for index, row in enumerate(records):
            if not isinstance(row, Mapping):
                raise TypeError(
                    f"Baris operational_hours ke-{index} harus berupa Mapping, "
                    f"bukan {type(row).__name__}."
                )
            raw_weekday = row.get("weekday")
            raw_date = row.get("specific_date")
            has_weekday = raw_weekday is not None
            has_date = raw_date is not None
            if has_weekday == has_date:
                raise ValueError(
                    f"Baris operational_hours ke-{index} wajib mengisi tepat satu "
                    "dari weekday atau specific_date."
                )

            is_closed = validate_bool(row.get("is_closed", False), "is_closed")
            raw_open = row.get("opens_at")
            raw_close = row.get("closes_at")

            if is_closed:
                if raw_open is not None or raw_close is not None:
                    raise ValueError(
                        f"Baris operational_hours ke-{index} dengan is_closed=True "
                        "tidak boleh mengisi opens_at atau closes_at."
                    )
                if has_weekday:
                    wd = _validate_weekday(raw_weekday)
                    if wd in weekly_open:
                        raise ValueError(
                            f"Konflik baris operational_hours untuk weekday={wd}: "
                            "campuran tutup dan buka."
                        )
                    weekly_closed.add(wd)
                else:
                    sd = parse_date(raw_date, "specific_date")
                    if sd in override_open:
                        raise ValueError(
                            f"Konflik baris operational_hours untuk tanggal "
                            f"{sd.isoformat()}: campuran tutup dan buka."
                        )
                    override_closed.add(sd)
            else:
                if raw_open is None or raw_close is None:
                    raise ValueError(
                        f"Baris operational_hours ke-{index} dengan is_closed=False "
                        "wajib mengisi opens_at dan closes_at."
                    )
                interval = TimeInterval(opens_at=raw_open, closes_at=raw_close)
                if has_weekday:
                    wd = _validate_weekday(raw_weekday)
                    if wd in weekly_closed:
                        raise ValueError(
                            f"Konflik baris operational_hours untuk weekday={wd}: "
                            "campuran buka dan tutup."
                        )
                    weekly_open.setdefault(wd, []).append(interval)
                else:
                    sd = parse_date(raw_date, "specific_date")
                    if sd in override_closed:
                        raise ValueError(
                            f"Konflik baris operational_hours untuk tanggal "
                            f"{sd.isoformat()}: campuran buka dan tutup."
                        )
                    override_open.setdefault(sd, []).append(interval)

        date_overrides: dict[date, Iterable[TimeInterval]] = {
            d: () for d in override_closed
        }
        for d, intervals in override_open.items():
            date_overrides[d] = intervals

        return cls(
            weekly_schedule=weekly_open,
            date_overrides=date_overrides,
            tz=tz,
            max_search_days=max_search_days,
        )

    @property
    def tz(self) -> tzinfo:
        """Timezone aktif kalender operasional."""
        return self._tz

    @property
    def max_search_days(self) -> int:
        """Batas pencarian hari ke depan saat mencari jam buka berikutnya."""
        return self._max_search_days

    def set_weekly_intervals(
        self,
        weekday: int,
        intervals: Iterable[TimeInterval],
    ) -> None:
        """Mengatur ulang interval buka untuk satu hari mingguan (0..6)."""
        valid_day = _validate_weekday(weekday)
        normalized = _normalize_intervals(intervals)
        if normalized:
            self._weekly_schedule[valid_day] = normalized
        else:
            self._weekly_schedule.pop(valid_day, None)

    def set_date_override(
        self,
        target_date: date | str,
        intervals: Iterable[TimeInterval],
    ) -> None:
        """Mengatur override tanggal khusus (interval kosong berarti libur)."""
        valid_date = parse_date(target_date, "target_date")
        self._date_overrides[valid_date] = _normalize_intervals(intervals)

    def add_holiday(self, target_date: date | str) -> None:
        """Menandai satu tanggal tertentu sebagai hari libur penuh."""
        self.set_date_override(target_date, ())

    def remove_date_override(self, target_date: date | str) -> bool:
        """Menghapus override atau libur pada suatu tanggal.

        Returns:
            ``True`` jika override memang ada dan berhasil dihapus.
        """
        valid_date = parse_date(target_date, "target_date")
        return self._date_overrides.pop(valid_date, None) is not None

    def intervals_for_date(self, target_date: date | str) -> tuple[TimeInterval, ...]:
        """Mengembalikan tuple interval buka efektif untuk ``target_date``."""
        valid_date = parse_date(target_date, "target_date")
        return self._intervals_for_date_raw(valid_date)

    def is_holiday(self, target_date: date | str) -> bool:
        """Mengembalikan ``True`` jika tanggal ditandai tutup lewat override."""
        valid_date = parse_date(target_date, "target_date")
        return valid_date in self._date_overrides and not self._date_overrides[valid_date]

    def is_working_day(self, target_date: date | str) -> bool:
        """Mengembalikan ``True`` jika tanggal memiliki minimal satu interval buka."""
        return bool(self.intervals_for_date(target_date))

    def has_open_schedule(self, from_date: date | str | None = None) -> bool:
        """Memeriksa apakah kalender masih memiliki jadwal buka ke depan."""
        if self._weekly_schedule:
            return True
        if from_date is None:
            return any(bool(ivs) for ivs in self._date_overrides.values())
        start_d = parse_date(from_date, "from_date")
        return any(d >= start_d and bool(ivs) for d, ivs in self._date_overrides.items())

    def is_open(self, dt: datetime | str) -> bool:
        """Mengembalikan ``True`` jika ``dt`` berada di dalam ``[opens_at, closes_at)``."""
        dt_local = self._to_local(dt, "dt")
        local_time = dt_local.time()
        for interval in self._intervals_for_date_raw(dt_local.date()):
            if interval.contains(local_time):
                return True
        return False

    def working_duration(
        self,
        start: datetime | str,
        end: datetime | str,
    ) -> timedelta:
        """Menghitung total irisan durasi operasional pada ``[start, end)``.

        Raises:
            ValueError: Jika ``start``/``end`` tidak timezone-aware atau
                ``end < start``.
        """
        start_local = self._to_local(start, "start")
        end_local = self._to_local(end, "end")
        if end_local < start_local:
            raise ValueError(
                "Waktu end tidak boleh lebih awal dari start."
            )
        if end_local == start_local:
            return timedelta(0)

        start_date = start_local.date()
        end_date = end_local.date()

        if start_date == end_date:
            return self._overlap_on_date(start_date, start_local, end_local)

        total = self._overlap_on_date(start_date, start_local, None)
        cursor = start_date + timedelta(days=1)
        while cursor < end_date:
            total += _sum_intervals_duration(self._intervals_for_date_raw(cursor))
            cursor += timedelta(days=1)
        total += self._overlap_on_date(end_date, None, end_local)
        return total

    def working_minutes(
        self,
        start: datetime | str,
        end: datetime | str,
    ) -> float:
        """Menghitung jumlah menit operasional pada rentang ``[start, end)``."""
        return self.working_duration(start, end).total_seconds() / 60.0

    def add_working_duration(
        self,
        start: datetime | str,
        duration: timedelta,
    ) -> datetime:
        """Menambahkan durasi kerja eksak dan mengembalikan waktu selesai ambang.

        Jika ambang jatuh tepat pada jam tutup, waktu tutup tersebut tetap
        dikembalikan (sesuai aturan Aging QDEMIC). Untuk ``duration == 0``,
        ``start`` yang telah dinormalisasi ke timezone kalender dikembalikan.

        Raises:
            TypeError: Jika ``duration`` bukan ``timedelta``.
            ValueError: Jika ``duration`` negatif atau tidak ada jadwal buka
                yang mencukupi dalam batas ``max_search_days``.
        """
        start_local = self._to_local(start, "start")
        if not isinstance(duration, timedelta):
            raise TypeError(
                f"duration harus berupa timedelta, bukan {type(duration).__name__}."
            )
        if duration < timedelta(0):
            raise ValueError("duration tidak boleh bernilai negatif.")
        if duration == timedelta(0):
            return start_local

        start_date = start_local.date()
        latest_override = self._latest_open_override_date()
        if not self._weekly_schedule and (
            latest_override is None or latest_override < start_date
        ):
            raise ValueError(
                "Kalender tidak memiliki jadwal operasional terbuka mulai dari "
                f"{start_date.isoformat()}."
            )

        remaining = duration
        for offset in range(self._max_search_days):
            day = start_date + timedelta(days=offset)
            if not self._weekly_schedule and latest_override is not None and day > latest_override:
                break
            for interval in self._intervals_for_date_raw(day):
                open_dt = datetime.combine(day, interval.opens_at, tzinfo=self._tz)
                close_dt = datetime.combine(day, interval.closes_at, tzinfo=self._tz)
                seg_start = max(start_local, open_dt) if offset == 0 else open_dt
                if seg_start >= close_dt:
                    continue
                available = close_dt - seg_start
                if remaining <= available:
                    return seg_start + remaining
                remaining -= available

        raise ValueError(
            "Jadwal operasional tidak mencukupi untuk menambahkan durasi "
            f"{duration} sejak {start_local.isoformat()} "
            f"(batas pencarian {self._max_search_days} hari)."
        )

    def add_working_minutes(
        self,
        start: datetime | str,
        minutes: int | float,
    ) -> datetime:
        """Menambahkan sejumlah menit operasional sejak ``start``."""
        duration = _validate_non_negative_minutes(minutes, "minutes")
        return self.add_working_duration(start, duration)

    def next_open_time(self, dt: datetime | str) -> datetime:
        """Mengembalikan waktu buka terdekat pada atau setelah ``dt``.

        Jika ``dt`` sudah berada di dalam interval buka, ``dt`` (dinormalisasi
        ke timezone kalender) langsung dikembalikan.

        Raises:
            ValueError: Jika tidak ada waktu buka yang ditemukan dalam batas
                ``max_search_days``.
        """
        dt_local = self._to_local(dt, "dt")
        start_date = dt_local.date()
        latest_override = self._latest_open_override_date()
        if not self._weekly_schedule and (
            latest_override is None or latest_override < start_date
        ):
            raise ValueError(
                "Kalender tidak memiliki jadwal operasional terbuka mulai dari "
                f"{start_date.isoformat()}."
            )

        for offset in range(self._max_search_days):
            day = start_date + timedelta(days=offset)
            if not self._weekly_schedule and latest_override is not None and day > latest_override:
                break
            for interval in self._intervals_for_date_raw(day):
                open_dt = datetime.combine(day, interval.opens_at, tzinfo=self._tz)
                close_dt = datetime.combine(day, interval.closes_at, tzinfo=self._tz)
                if offset == 0:
                    if open_dt <= dt_local < close_dt:
                        return dt_local
                    if dt_local < open_dt:
                        return open_dt
                else:
                    return open_dt

        raise ValueError(
            f"Tidak ditemukan waktu buka operasional dalam {self._max_search_days} "
            f"hari sejak {start_date.isoformat()}."
        )

    def next_close_time(self, dt: datetime | str) -> datetime | None:
        """Mengembalikan waktu tutup interval aktif saat ``dt``, atau ``None`` jika tutup."""
        dt_local = self._to_local(dt, "dt")
        local_time = dt_local.time()
        for interval in self._intervals_for_date_raw(dt_local.date()):
            if interval.contains(local_time):
                return datetime.combine(
                    dt_local.date(), interval.closes_at, tzinfo=self._tz
                )
        return None

    def weekly_schedule(self) -> dict[int, tuple[TimeInterval, ...]]:
        """Mengembalikan salinan jadwal mingguan (hanya hari yang buka)."""
        return dict(self._weekly_schedule)

    def date_overrides(self) -> dict[date, tuple[TimeInterval, ...]]:
        """Mengembalikan salinan seluruh override tanggal khusus."""
        return dict(self._date_overrides)

    def holidays(self) -> list[date]:
        """Mengembalikan daftar terurut seluruh tanggal libur override."""
        return sorted(
            d for d, intervals in self._date_overrides.items() if not intervals
        )

    def copy(self) -> OperatingCalendar:
        """Membuat salinan independen kalender operasional."""
        return OperatingCalendar(
            weekly_schedule=self._weekly_schedule,
            date_overrides=self._date_overrides,
            tz=self._tz,
            max_search_days=self._max_search_days,
        )

    def to_operational_hours_records(self) -> list[dict[str, Any]]:
        """Mengekspor kalender ke format baris tabel ``operational_hours`` (ERD)."""
        records: list[dict[str, Any]] = []
        for weekday in sorted(self._weekly_schedule):
            for interval in self._weekly_schedule[weekday]:
                records.append(
                    {
                        "weekday": weekday,
                        "specific_date": None,
                        "opens_at": interval.opens_at.isoformat(),
                        "closes_at": interval.closes_at.isoformat(),
                        "is_closed": False,
                    }
                )
        for target_date in sorted(self._date_overrides):
            intervals = self._date_overrides[target_date]
            if not intervals:
                records.append(
                    {
                        "weekday": None,
                        "specific_date": target_date.isoformat(),
                        "opens_at": None,
                        "closes_at": None,
                        "is_closed": True,
                    }
                )
            else:
                for interval in intervals:
                    records.append(
                        {
                            "weekday": None,
                            "specific_date": target_date.isoformat(),
                            "opens_at": interval.opens_at.isoformat(),
                            "closes_at": interval.closes_at.isoformat(),
                            "is_closed": False,
                        }
                    )
        return records

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi konfigurasi kalender ke dictionary JSON-serializable."""
        return {
            "timezone": self._tz.tzname(datetime(2026, 1, 1, tzinfo=self._tz)),
            "weekly_schedule": {
                str(day): [iv.to_dict() for iv in intervals]
                for day, intervals in sorted(self._weekly_schedule.items())
            },
            "date_overrides": {
                target_date.isoformat(): [iv.to_dict() for iv in intervals]
                for target_date, intervals in sorted(self._date_overrides.items())
            },
            "holidays": [d.isoformat() for d in self.holidays()],
            "max_search_days": self._max_search_days,
        }

    def _intervals_for_date_raw(self, target_date: date) -> tuple[TimeInterval, ...]:
        override = self._date_overrides.get(target_date)
        if override is not None:
            return override
        return self._weekly_schedule.get(target_date.weekday(), ())

    def _latest_open_override_date(self) -> date | None:
        open_dates = [d for d, ivs in self._date_overrides.items() if ivs]
        return max(open_dates) if open_dates else None

    def _to_local(self, dt: datetime | str, field_name: str) -> datetime:
        return ensure_aware_datetime(dt, field_name, to_wib=False).astimezone(self._tz)

    def _overlap_on_date(
        self,
        day: date,
        lower_bound: datetime | None,
        upper_bound: datetime | None,
    ) -> timedelta:
        total = timedelta(0)
        for interval in self._intervals_for_date_raw(day):
            open_dt = datetime.combine(day, interval.opens_at, tzinfo=self._tz)
            close_dt = datetime.combine(day, interval.closes_at, tzinfo=self._tz)
            seg_start = open_dt if lower_bound is None else max(open_dt, lower_bound)
            seg_end = close_dt if upper_bound is None else min(close_dt, upper_bound)
            if seg_end > seg_start:
                total += seg_end - seg_start
        return total

    def __repr__(self) -> str:
        open_days = sorted(self._weekly_schedule)
        return (
            f"OperatingCalendar(open_weekdays={open_days}, "
            f"overrides={len(self._date_overrides)}, tz={self._tz!r})"
        )


__all__ = [
    "OperatingCalendar",
    "TimeInterval",
    "parse_date",
    "parse_time",
]