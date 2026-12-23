"""Moving Average berbasis circular buffer manual per layanan untuk QDEMIC.

Setiap layanan menyimpan maksimal ``window_size`` (default 10) durasi aktual
tahap AI terakhir di dalam larik melingkar berukuran tetap tanpa menggunakan
``collections.deque``. Penjumlahan berjalan memakai ``Decimal`` agar terhindar
dari galat pembulatan floating point saat sampel tertua dikurangi berulang kali.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Any, Final

from algorithms.models import (
    Identifier,
    ServiceConfig,
    ensure_aware_datetime,
    validate_bool,
    validate_identifier,
    validate_int,
    validate_positive_number,
)

DEFAULT_WINDOW_SIZE: Final[int] = 10


def _to_decimal(value: int | float, field_name: str = "duration_minutes") -> Decimal:
    """Memvalidasi angka positif terbatas lalu mengonversinya ke ``Decimal``."""
    validated = validate_positive_number(value, field_name)
    return Decimal(str(validated))


class CircularDurationBuffer:
    """Penyangga melingkar (circular buffer) berukuran tetap untuk satu layanan.

    Seluruh operasi ``add()``, ``average()``, ``is_empty()``, ``is_full()``,
    dan ``count`` berjalan dalam waktu $O(1)$ dengan ruang $O(w)$.
    """

    def __init__(self, capacity: int = DEFAULT_WINDOW_SIZE) -> None:
        """Membuat circular buffer kosong berkapasitas ``capacity``.

        Args:
            capacity: Jumlah maksimal sampel durasi terakhir (harus ``>= 1``).

        Raises:
            ValueError: Jika ``capacity`` bukan integer atau kurang dari 1.
        """
        validated_capacity = validate_int(capacity, "capacity", min_value=1)
        self._capacity: int = validated_capacity
        self._buffer: list[Decimal] = [Decimal(0)] * validated_capacity
        self._write_index: int = 0
        self._count: int = 0
        self._running_sum: Decimal = Decimal(0)
        self._total_recorded: int = 0

    @property
    def capacity(self) -> int:
        """Kapasitas maksimum sampel yang disimpan di dalam buffer."""
        return self._capacity

    @property
    def count(self) -> int:
        """Jumlah sampel aktual yang saat ini berada di dalam buffer."""
        return self._count

    @property
    def total_recorded(self) -> int:
        """Total sampel valid yang pernah dimasukkan sejak buffer dibuat."""
        return self._total_recorded

    @property
    def running_sum(self) -> float:
        """Jumlah berjalan seluruh sampel aktif di dalam buffer (menit)."""
        return float(self._running_sum)

    def add(self, duration_minutes: int | float) -> float:
        """Menambahkan satu durasi aktual (> 0 menit) dalam waktu $O(1)$.

        Jika buffer sudah penuh, sampel tertua pada ``_write_index`` dikurangi
        dari jumlah berjalan lalu ditimpa oleh sampel baru.

        Args:
            duration_minutes: Durasi aktual layanan dalam menit (positif terbatas).

        Returns:
            Nilai rata-rata terbaru setelah sampel dimasukkan.

        Raises:
            ValueError: Jika ``duration_minutes`` bukan angka positif terbatas.
        """
        sample = _to_decimal(duration_minutes, "duration_minutes")

        if self._count < self._capacity:
            self._buffer[self._write_index] = sample
            self._running_sum += sample
            self._count += 1
        else:
            oldest = self._buffer[self._write_index]
            self._buffer[self._write_index] = sample
            self._running_sum = self._running_sum - oldest + sample
            # Jaga-jaga bila skala eksponen ekstrem melebihi presisi Decimal 28 digit.
            if self._running_sum <= 0:
                self._running_sum = sum(self._buffer, Decimal(0))

        self._write_index = (self._write_index + 1) % self._capacity
        self._total_recorded += 1
        return float(self._running_sum / Decimal(self._count))

    def average(self) -> float | None:
        """Mengembalikan rata-rata sampel aktif ($O(1)$), atau ``None`` jika kosong."""
        if self._count == 0:
            return None
        return float(self._running_sum / Decimal(self._count))

    def is_empty(self) -> bool:
        """Mengembalikan ``True`` jika belum ada sampel yang tersimpan."""
        return self._count == 0

    def is_full(self) -> bool:
        """Mengembalikan ``True`` jika jumlah sampel mencapai kapasitas."""
        return self._count == self._capacity

    def samples(self) -> list[float]:
        """Mengembalikan daftar sampel aktif dari tertua ke terbaru tanpa mutasi."""
        if self._count == 0:
            return []
        start = (self._write_index - self._count) % self._capacity
        return [
            float(self._buffer[(start + offset) % self._capacity])
            for offset in range(self._count)
        ]

    def clear(self) -> None:
        """Mengosongkan isi buffer dan mereset jumlah berjalan ke nol."""
        self._buffer = [Decimal(0)] * self._capacity
        self._write_index = 0
        self._count = 0
        self._running_sum = Decimal(0)
        self._total_recorded = 0

    def copy(self) -> CircularDurationBuffer:
        """Membuat salinan independen buffer beserta seluruh state internalnya."""
        cloned = CircularDurationBuffer(self._capacity)
        cloned._buffer = list(self._buffer)
        cloned._write_index = self._write_index
        cloned._count = self._count
        cloned._running_sum = self._running_sum
        cloned._total_recorded = self._total_recorded
        return cloned

    def resized(self, new_capacity: int) -> CircularDurationBuffer:
        """Membuat buffer baru berkapasitas ``new_capacity`` dengan sampel terbaru."""
        validated = validate_int(new_capacity, "new_capacity", min_value=1)
        new_buffer = CircularDurationBuffer(validated)
        for sample in self.samples()[-validated:]:
            new_buffer.add(sample)
        new_buffer._total_recorded = self._total_recorded
        return new_buffer

    def validate_invariants(self) -> bool:
        """Memeriksa konsistensi kapasitas, pointer, nilai sampel, dan jumlah berjalan."""
        if len(self._buffer) != self._capacity:
            return False
        if not (0 <= self._count <= self._capacity):
            return False
        if not (0 <= self._write_index < self._capacity):
            return False
        if self._total_recorded < self._count:
            return False

        expected_sum = Decimal(0)
        if self._count < self._capacity:
            if self._write_index != self._count:
                return False
            for idx in range(self._count):
                val = self._buffer[idx]
                if val <= 0:
                    return False
                expected_sum += val
            for idx in range(self._count, self._capacity):
                if self._buffer[idx] != 0:
                    return False
        else:
            for val in self._buffer:
                if val <= 0:
                    return False
                expected_sum += val

        return self._running_sum == expected_sum

    def __len__(self) -> int:
        return self._count

    def __bool__(self) -> bool:
        return self._count > 0

    def __repr__(self) -> str:
        return (
            f"CircularDurationBuffer(capacity={self._capacity}, "
            f"count={self._count}, average={self.average()!r})"
        )


class MovingAverageTracker:
    """Pengelola Moving Average durasi pelayanan aktual untuk banyak layanan.

    Menyimpan satu ``CircularDurationBuffer`` per ``service_id`` dan nilai
    fallback ``spm_minutes`` untuk layanan yang belum memiliki riwayat sampel.
    Durasi aktual tidak pernah dipotong berdasarkan nilai SPM.
    """

    def __init__(
        self,
        *,
        window_size: int = DEFAULT_WINDOW_SIZE,
        service_configs: Iterable[ServiceConfig] | None = None,
    ) -> None:
        """Membuat pelacak Moving Average baru.

        Args:
            window_size: Ukuran jendela sampel default per layanan (default: 10).
            service_configs: Kumpulan ``ServiceConfig`` awal opsional untuk
                mendaftarkan nilai awal ``spm_minutes``.

        Raises:
            ValueError: Jika ``window_size`` bukan integer positif.
            TypeError: Jika elemen ``service_configs`` bukan ``ServiceConfig``.
        """
        self._window_size: int = validate_int(window_size, "window_size", min_value=1)
        self._buffers: dict[Identifier, CircularDurationBuffer] = {}
        self._spm_defaults: dict[Identifier, float] = {}

        if service_configs is not None:
            for config in service_configs:
                self.register_service_config(config)

    @property
    def window_size(self) -> int:
        """Ukuran jendela sampel default untuk layanan baru."""
        return self._window_size

    def register_service(
        self,
        service_id: Identifier,
        spm_minutes: int | float,
        *,
        window_size: int | None = None,
    ) -> None:
        """Mendaftarkan atau memperbarui nilai fallback SPM untuk satu layanan.

        Sampel aktual yang sudah tersimpan tetap dipertahankan. Jika
        ``window_size`` diberikan dan berbeda dari kapasitas saat ini, buffer
        disesuaikan sambil mempertahankan sampel terbaru.
        """
        sid = validate_identifier(service_id, "service_id")
        validated_spm = float(validate_positive_number(spm_minutes, "spm_minutes"))
        target_window = (
            self._window_size
            if window_size is None
            else validate_int(window_size, "window_size", min_value=1)
        )

        self._spm_defaults[sid] = validated_spm
        existing = self._buffers.get(sid)
        if existing is None:
            self._buffers[sid] = CircularDurationBuffer(target_window)
        elif window_size is not None and existing.capacity != target_window:
            self._buffers[sid] = existing.resized(target_window)

    def register_service_config(
        self,
        config: ServiceConfig,
        *,
        window_size: int | None = None,
    ) -> None:
        """Mendaftarkan fallback SPM langsung dari objek ``ServiceConfig``."""
        if not isinstance(config, ServiceConfig):
            raise TypeError(
                "config harus berupa instance ServiceConfig, "
                f"bukan {type(config).__name__}."
            )
        self.register_service(
            config.service_id,
            config.spm_minutes,
            window_size=window_size,
        )

    def record_duration(
        self,
        service_id: Identifier,
        duration_minutes: int | float | None,
        *,
        is_failure: bool = False,
    ) -> float | None:
        """Mencatat satu durasi aktual tahap AI untuk ``service_id``.

        Kegagalan koneksi/eksekusi (``is_failure=True``) diabaikan agar tidak
        mencemari estimasi waktu tunggu.

        Args:
            service_id: ID layanan terkait.
            duration_minutes: Durasi aktual dalam menit (wajib ``> 0`` jika
                ``is_failure=False``).
            is_failure: Tandai ``True`` bila eksekusi gagal sehingga sampel
                harus dilewati.

        Returns:
            Rata-rata terbaru (atau fallback SPM jika masih kosong; ``None``
            jika diabaikan dan belum ada data maupun SPM).

        Raises:
            ValueError: Jika ``service_id``, ``is_failure``, atau
                ``duration_minutes`` tidak valid.
        """
        sid = validate_identifier(service_id, "service_id")
        validate_bool(is_failure, "is_failure")

        if is_failure:
            return self.get_average(sid)

        if duration_minutes is None:
            raise ValueError(
                "duration_minutes tidak boleh bernilai None saat is_failure=False."
            )

        buffer = self._buffers.get(sid)
        if buffer is None:
            buffer = CircularDurationBuffer(self._window_size)
            self._buffers[sid] = buffer

        return buffer.add(duration_minutes)

    def record_from_timestamps(
        self,
        service_id: Identifier,
        started_at: datetime | str,
        ended_at: datetime | str,
        *,
        is_failure: bool = False,
    ) -> float | None:
        """Mencatat durasi aktual berdasarkan selisih ``started_at`` dan ``ended_at``.

        Raises:
            ValueError: Jika timestamp tidak timezone-aware, ``ended_at < started_at``,
                atau durasi bernilai nol ketika ``is_failure=False``.
        """
        sid = validate_identifier(service_id, "service_id")
        validate_bool(is_failure, "is_failure")
        start_dt = ensure_aware_datetime(started_at, "started_at")
        end_dt = ensure_aware_datetime(ended_at, "ended_at")
        if end_dt < start_dt:
            raise ValueError("Nilai ended_at tidak boleh lebih awal dari started_at.")

        if is_failure:
            return self.get_average(sid)

        elapsed_minutes = (end_dt - start_dt).total_seconds() / 60.0
        if elapsed_minutes <= 0:
            raise ValueError(
                "Durasi pelayanan aktual harus lebih besar dari 0 menit."
            )
        return self.record_duration(sid, elapsed_minutes, is_failure=False)

    def get_average(
        self,
        service_id: Identifier,
        default: int | float | None = None,
    ) -> float | None:
        """Mengambil estimasi durasi rata-rata satu layanan dalam menit.

        Urutan resolusi:
        1. Rata-rata sampel aktual pada circular buffer (bila ``count > 0``).
        2. Nilai fallback ``spm_minutes`` yang terdaftar.
        3. Argumen ``default`` (bila disediakan).
        4. ``None`` jika tidak ada satu pun sumber yang tersedia.
        """
        sid = validate_identifier(service_id, "service_id")
        buffer = self._buffers.get(sid)
        if buffer is not None:
            avg = buffer.average()
            if avg is not None:
                return avg

        spm = self._spm_defaults.get(sid)
        if spm is not None:
            return spm

        if default is not None:
            return float(validate_positive_number(default, "default"))
        return None

    def get_average_source(self, service_id: Identifier) -> str | None:
        """Mengembalikan sumber rata-rata aktif: ``moving_average``, ``spm_fallback``, atau ``None``."""
        sid = validate_identifier(service_id, "service_id")
        buffer = self._buffers.get(sid)
        if buffer is not None and not buffer.is_empty():
            return "moving_average"
        if sid in self._spm_defaults:
            return "spm_fallback"
        return None

    def get_sample_count(self, service_id: Identifier) -> int:
        """Mengembalikan jumlah sampel aktual tersimpan untuk ``service_id``."""
        sid = validate_identifier(service_id, "service_id")
        buffer = self._buffers.get(sid)
        return 0 if buffer is None else buffer.count

    def get_samples(self, service_id: Identifier) -> list[float]:
        """Mengembalikan daftar sampel aktif (tertua ke terbaru) tanpa mutasi."""
        sid = validate_identifier(service_id, "service_id")
        buffer = self._buffers.get(sid)
        return [] if buffer is None else buffer.samples()

    def get_spm(self, service_id: Identifier) -> float | None:
        """Mengembalikan nilai fallback SPM terdaftar untuk ``service_id``."""
        sid = validate_identifier(service_id, "service_id")
        return self._spm_defaults.get(sid)

    def get_service_stats(self, service_id: Identifier) -> dict[str, Any]:
        """Mengembalikan ringkasan statistik JSON-serializable satu layanan."""
        sid = validate_identifier(service_id, "service_id")
        buffer = self._buffers.get(sid)
        return {
            "service_id": sid,
            "window_size": self._window_size if buffer is None else buffer.capacity,
            "sample_count": 0 if buffer is None else buffer.count,
            "total_recorded": 0 if buffer is None else buffer.total_recorded,
            "running_sum": 0.0 if buffer is None else buffer.running_sum,
            "average_minutes": self.get_average(sid),
            "spm_minutes": self._spm_defaults.get(sid),
            "source": self.get_average_source(sid),
            "samples": [] if buffer is None else buffer.samples(),
        }

    def service_ids(self) -> list[Identifier]:
        """Mengembalikan daftar seluruh ``service_id`` yang terdaftar atau bersampel."""
        seen: dict[Identifier, None] = {}
        for sid in self._spm_defaults:
            seen[sid] = None
        for sid in self._buffers:
            seen[sid] = None
        return list(seen)

    def clear_service(
        self,
        service_id: Identifier,
        *,
        remove_spm: bool = False,
    ) -> bool:
        """Menghapus sampel historis (dan opsional fallback SPM) satu layanan.

        Returns:
            ``True`` jika layanan ditemukan dan dibersihkan.
        """
        sid = validate_identifier(service_id, "service_id")
        validate_bool(remove_spm, "remove_spm")
        found = sid in self._buffers or (remove_spm and sid in self._spm_defaults)
        if sid in self._buffers:
            if remove_spm:
                del self._buffers[sid]
            else:
                self._buffers[sid].clear()
        if remove_spm:
            self._spm_defaults.pop(sid, None)
        return found

    def clear_all(self, *, remove_spm: bool = False) -> None:
        """Membersihkan seluruh buffer layanan (dan opsional seluruh SPM)."""
        validate_bool(remove_spm, "remove_spm")
        if remove_spm:
            self._buffers.clear()
            self._spm_defaults.clear()
        else:
            for buffer in self._buffers.values():
                buffer.clear()

    def copy(self) -> MovingAverageTracker:
        """Membuat salinan independen untuk simulasi estimator non-destruktif."""
        cloned = MovingAverageTracker(window_size=self._window_size)
        cloned._spm_defaults = dict(self._spm_defaults)
        cloned._buffers = {
            sid: buffer.copy() for sid, buffer in self._buffers.items()
        }
        return cloned

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi seluruh state pelacak ke dictionary JSON-serializable."""
        return {
            "window_size": self._window_size,
            "services": [
                self.get_service_stats(sid) for sid in self.service_ids()
            ],
        }

    def validate_invariants(self) -> bool:
        """Memvalidasi konsistensi seluruh circular buffer layanan."""
        return all(buffer.validate_invariants() for buffer in self._buffers.values())

    def __len__(self) -> int:
        return len(self.service_ids())

    def __repr__(self) -> str:
        return (
            f"MovingAverageTracker(window_size={self._window_size}, "
            f"services={len(self)})"
        )


__all__ = [
    "CircularDurationBuffer",
    "DEFAULT_WINDOW_SIZE",
    "MovingAverageTracker",
]