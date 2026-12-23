"""Priority Queue manual dengan tiga Binary Min-Heap terpisah (HIGH/MEDIUM/LOW).

Setiap heap memakai kunci ``(queue_entered_at, entry_seq)`` agar urutan FIFO
di dalam tingkat prioritas yang sama tetap terjaga. Peta ``_ticket_priorities``
yang dipasangkan dengan peta posisi internal tiap ``BinaryMinHeap`` memastikan
pencarian lokasi tiket ``ticket_id -> (tingkat, indeks)`` berjalan $O(1)$
rata-rata tanpa memindai seluruh antrean.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Any

from algorithms.binary_heap import BinaryMinHeap
from algorithms.enums import PRIORITY_EXECUTION_ORDER, Priority, TicketStatus
from algorithms.models import (
    EMPTY,
    Identifier,
    Ticket,
    ensure_aware_datetime,
    validate_bool,
    validate_identifier,
    validate_int,
    validate_non_empty_str,
)


def _ticket_queue_key(ticket: Ticket) -> tuple[datetime, int]:
    """Fungsi ekstraksi kunci pengurutan FIFO di dalam satu heap prioritas."""
    return ticket.queue_key


def _ticket_id_key(ticket: Ticket) -> Identifier:
    """Fungsi ekstraksi ID unik tiket untuk peta posisi heap."""
    return ticket.ticket_id


def _is_valid_lookup_id(ticket_id: Any) -> bool:
    """Pemeriksaan aman untuk operasi pencarian baca tanpa melempar error."""
    if ticket_id is None or ticket_id is EMPTY or isinstance(ticket_id, bool):
        return False
    return isinstance(ticket_id, (str, int)) and (
        not isinstance(ticket_id, str) or bool(ticket_id.strip())
    )


def _create_empty_heap() -> BinaryMinHeap[Ticket]:
    """Membuat satu instance ``BinaryMinHeap`` kosong untuk tiket antrean."""
    return BinaryMinHeap(key_func=_ticket_queue_key, id_func=_ticket_id_key)


class PriorityQueue:
    """Antrean prioritas QDEMIC dengan tiga Binary Min-Heap terpisah.

    Tidak menggunakan ``heapq`` maupun ``queue.PriorityQueue``. Seluruh tiket
    yang disimpan harus berstatus ``WAITING`` dan memiliki ``ticket_id`` serta
    ``entry_seq`` yang unik di antara tiket yang sedang menunggu.
    """

    def __init__(
        self,
        tickets: Iterable[Ticket] | None = None,
        *,
        initial_entry_seq: int = 1,
    ) -> None:
        """Membuat Priority Queue kosong atau membangunnya via ``heapify``.

        Args:
            tickets: Kumpulan tiket ``WAITING`` awal opsional.
            initial_entry_seq: Nomor urut awal untuk ``entry_seq`` otomatis.

        Raises:
            ValueError: Jika ``initial_entry_seq`` negatif/bukan int atau jika
                data tiket awal melanggar kontrak validasi.
        """
        validated_start = validate_int(
            initial_entry_seq, "initial_entry_seq", min_value=0
        )
        self._heaps: dict[Priority, BinaryMinHeap[Ticket]] = {
            priority: _create_empty_heap() for priority in PRIORITY_EXECUTION_ORDER
        }
        self._ticket_priorities: dict[Identifier, Priority] = {}
        self._active_entry_seqs: set[int] = set()
        self._next_entry_seq: int = validated_start

        if tickets is not None:
            self.heapify(tickets)

    @property
    def next_entry_seq(self) -> int:
        """Nomor urut ``entry_seq`` otomatis berikutnya yang akan diterbitkan."""
        return self._next_entry_seq

    def allocate_entry_seq(self) -> int:
        """Memesan dan mengembalikan satu ``entry_seq`` monotonik baru."""
        seq = self._next_entry_seq
        self._next_entry_seq += 1
        return seq

    def insert(self, ticket: Ticket) -> Ticket:
        """Memasukkan satu tiket ``WAITING`` ke heap sesuai prioritas saat ini.

        Jika ``ticket.entry_seq`` bernilai ``None``, nomor urut otomatis akan
        diberikan secara monotonik. Objek yang disimpan adalah salinan defensif
        sehingga mutasi eksternal tidak merusak struktur heap.

        Args:
            ticket: Objek ``Ticket`` berstatus ``WAITING``.

        Returns:
            Salinan ``Ticket`` yang tersimpan di dalam antrean (lengkap dengan
            ``entry_seq`` final).

        Raises:
            TypeError: Jika ``ticket`` bukan instance ``Ticket``.
            ValueError: Jika status bukan ``WAITING``, ``ticket_id`` duplikat,
                atau ``entry_seq`` sudah dipakai tiket menunggu lain.
        """
        self._require_waiting_ticket(ticket)

        if ticket.ticket_id in self._ticket_priorities:
            raise ValueError(
                f"Duplikasi ticket_id di dalam PriorityQueue: {ticket.ticket_id!r}."
            )

        if ticket.entry_seq is None:
            assigned_seq = self._next_entry_seq
            next_seq_after = self._next_entry_seq + 1
        else:
            if ticket.entry_seq in self._active_entry_seqs:
                raise ValueError(
                    f"Duplikasi entry_seq di dalam PriorityQueue: {ticket.entry_seq}."
                )
            assigned_seq = ticket.entry_seq
            next_seq_after = max(self._next_entry_seq, assigned_seq + 1)

        stored_ticket = ticket.copy(entry_seq=assigned_seq)
        priority = stored_ticket.current_priority

        self._heaps[priority].insert(stored_ticket)
        self._ticket_priorities[stored_ticket.ticket_id] = priority
        self._active_entry_seqs.add(assigned_seq)
        self._next_entry_seq = next_seq_after
        return stored_ticket.copy()

    def peek(self, priority: Priority | str | None = None) -> Ticket | Any:
        """Melihat tiket terdepan tanpa menghapusnya dalam waktu $O(1)$.

        Args:
            priority: Jika diberikan, melihat akar pada heap prioritas tersebut.
                Jika ``None``, memilih heap tertinggi yang tidak kosong
                (``HIGH -> MEDIUM -> LOW``).

        Returns:
            Salinan tiket terdepan, atau sentinel ``EMPTY`` jika antrean kosong.
        """
        if priority is not None:
            target = Priority.from_value(priority)
            item = self._heaps[target].peek()
            return EMPTY if item is EMPTY else item.copy()

        for level in PRIORITY_EXECUTION_ORDER:
            item = self._heaps[level].peek()
            if item is not EMPTY:
                return item.copy()
        return EMPTY

    def extract_min(self, priority: Priority | str | None = None) -> Ticket | Any:
        """Mengambil dan menghapus tiket terdepan dalam waktu $O(\\log n)$.

        Args:
            priority: Jika diberikan, mengekstrak dari heap prioritas tersebut.
                Jika ``None``, mengekstrak dari heap tertinggi yang tidak kosong
                (``HIGH -> MEDIUM -> LOW``).

        Returns:
            Tiket yang dikeluarkan, atau sentinel ``EMPTY`` jika antrean kosong.
        """
        target_heap: BinaryMinHeap[Ticket] | None = None
        if priority is not None:
            target = Priority.from_value(priority)
            if not self._heaps[target].is_empty():
                target_heap = self._heaps[target]
        else:
            for level in PRIORITY_EXECUTION_ORDER:
                if not self._heaps[level].is_empty():
                    target_heap = self._heaps[level]
                    break

        if target_heap is None:
            return EMPTY

        extracted = target_heap.extract_min()
        if extracted is EMPTY:
            return EMPTY

        del self._ticket_priorities[extracted.ticket_id]
        if extracted.entry_seq is not None:
            self._active_entry_seqs.discard(extracted.entry_seq)
        return extracted

    def remove(self, ticket_id: Identifier) -> Ticket | Any:
        """Menghapus tiket berdasarkan ``ticket_id`` dalam waktu $O(\\log n)$.

        Args:
            ticket_id: ID tiket yang ingin dihapus.

        Returns:
            Tiket yang dihapus, atau sentinel ``EMPTY`` jika tidak ditemukan.

        Raises:
            ValueError: Jika ``ticket_id`` tidak valid (misalnya ``None``,
                ``bool``, atau string kosong).
        """
        validated_id = validate_identifier(ticket_id, "ticket_id")
        priority = self._ticket_priorities.get(validated_id)
        if priority is None:
            return EMPTY

        removed = self._heaps[priority].remove(validated_id)
        if removed is EMPTY:
            return EMPTY

        del self._ticket_priorities[validated_id]
        if removed.entry_seq is not None:
            self._active_entry_seqs.discard(removed.entry_seq)
        return removed

    def update_priority(
        self,
        ticket_id: Identifier,
        new_priority: Priority | str,
        *,
        entered_at: datetime | str,
        reset_aging: bool = True,
        aging_started_at: datetime | str | None = None,
        entry_seq: int | None = None,
        increment_version: bool = True,
        clear_estimated_wait: bool = True,
    ) -> Ticket:
        """Memindahkan tiket ke belakang antrean prioritas baru ($O(\\log n)$).

        Mendukung kenaikan prioritas oleh Aging maupun perubahan manual oleh
        administrator (baik naik maupun turun) sambil mempertahankan
        ``ticket_number``. Validasi dilakukan sebelum menghapus tiket lama
        agar antrean tetap utuh jika terjadi error.

        Args:
            ticket_id: ID tiket yang sedang menunggu.
            new_priority: Prioritas tujuan (harus berbeda dari saat ini).
            entered_at: Waktu masuk tingkat prioritas baru (timezone-aware).
            reset_aging: Jika ``True``, waktu awal Aging diulang ke
                ``aging_started_at`` (jika diisi) atau ``entered_at``.
            aging_started_at: Override waktu awal Aging (hanya saat
                ``reset_aging=True``).
            entry_seq: Nomor urut masuk eksplisit (opsional; otomatis jika ``None``).
            increment_version: Jika ``True``, menaikkan ``version`` tiket 1 angka.
            clear_estimated_wait: Jika ``True``, mengosongkan ``estimated_wait``
                lama hingga dihitung ulang.

        Returns:
            Salinan tiket yang sudah dipindahkan ke heap tujuan.

        Raises:
            KeyError: Jika ``ticket_id`` tidak berada di dalam antrean.
            ValueError: Jika prioritas sama, ``entered_at`` mendahului waktu
                masuk lama, parameter Aging bertentangan, atau ``entry_seq``
                bentrok dengan tiket menunggu lain.
        """
        validated_id = validate_identifier(ticket_id, "ticket_id")
        target_priority = Priority.from_value(new_priority)
        validate_bool(reset_aging, "reset_aging")
        validate_bool(increment_version, "increment_version")
        validate_bool(clear_estimated_wait, "clear_estimated_wait")

        old_priority = self._ticket_priorities.get(validated_id)
        if old_priority is None:
            raise KeyError(
                f"Tiket tidak ditemukan di dalam PriorityQueue: {validated_id!r}."
            )

        if target_priority is old_priority:
            raise ValueError(
                f"Prioritas baru ({target_priority.value}) harus berbeda dari "
                f"prioritas saat ini. Gunakan requeue_back() untuk pindah ke "
                "belakang pada tingkat yang sama."
            )

        current_ticket = self._heaps[old_priority].get(validated_id)
        if current_ticket is None:
            raise KeyError(
                f"Tiket tidak ditemukan di dalam heap {old_priority.value}: "
                f"{validated_id!r}."
            )

        entered_dt = ensure_aware_datetime(entered_at, "entered_at")
        if (
            current_ticket.queue_entered_at is not None
            and entered_dt < current_ticket.queue_entered_at
        ):
            raise ValueError(
                "Waktu entered_at baru tidak boleh lebih awal dari "
                "queue_entered_at sebelumnya."
            )

        new_aging_dt = self._resolve_aging_start(
            current_ticket,
            entered_dt,
            reset_aging=reset_aging,
            aging_started_at=aging_started_at,
        )

        new_seq, next_seq_after = self._resolve_new_entry_seq(
            current_ticket.entry_seq, entry_seq
        )

        updated_ticket = current_ticket.copy(
            current_priority=target_priority,
            queue_entered_at=entered_dt,
            aging_started_at=new_aging_dt,
            entry_seq=new_seq,
            version=(
                current_ticket.version + 1
                if increment_version
                else current_ticket.version
            ),
            estimated_wait=None if clear_estimated_wait else current_ticket.estimated_wait,
        )

        self._heaps[old_priority].remove(validated_id)
        if current_ticket.entry_seq is not None:
            self._active_entry_seqs.discard(current_ticket.entry_seq)

        self._heaps[target_priority].insert(updated_ticket)
        self._ticket_priorities[validated_id] = target_priority
        self._active_entry_seqs.add(new_seq)
        self._next_entry_seq = next_seq_after
        return updated_ticket.copy()

    def requeue_back(
        self,
        ticket_id: Identifier,
        *,
        entered_at: datetime | str,
        description: str | None = None,
        reset_aging: bool = True,
        aging_started_at: datetime | str | None = None,
        entry_seq: int | None = None,
        increment_version: bool = True,
        clear_estimated_wait: bool = True,
    ) -> Ticket:
        """Memindahkan tiket ke paling belakang pada tingkat prioritas saat ini.

        Dipakai ketika pemohon mengedit tiket berstatus ``WAITING`` sehingga
        nomor tiket dan prioritas terkini tetap sama, tiket pindah ke belakang
        tingkatnya, dan waktu Aging diulang sesuai ketentuan proyek.

        Args:
            ticket_id: ID tiket yang sedang menunggu.
            entered_at: Waktu pengeditan/masuk ulang (timezone-aware).
            description: Deskripsi baru opsional.
            reset_aging: Jika ``True``, waktu awal Aging diulang.
            aging_started_at: Override waktu awal Aging opsional.
            entry_seq: Nomor urut masuk eksplisit (opsional; otomatis jika ``None``).
            increment_version: Jika ``True``, menaikkan ``version`` tiket 1 angka.
            clear_estimated_wait: Jika ``True``, mengosongkan ``estimated_wait`` lama.

        Returns:
            Salinan tiket yang sudah diperbarui dan berada di belakang antrean.

        Raises:
            KeyError: Jika ``ticket_id`` tidak ditemukan.
            ValueError: Jika waktu/deskripsi/``entry_seq`` tidak valid.
        """
        validated_id = validate_identifier(ticket_id, "ticket_id")
        validate_bool(reset_aging, "reset_aging")
        validate_bool(increment_version, "increment_version")
        validate_bool(clear_estimated_wait, "clear_estimated_wait")

        priority = self._ticket_priorities.get(validated_id)
        if priority is None:
            raise KeyError(
                f"Tiket tidak ditemukan di dalam PriorityQueue: {validated_id!r}."
            )

        current_ticket = self._heaps[priority].get(validated_id)
        if current_ticket is None:
            raise KeyError(
                f"Tiket tidak ditemukan di dalam heap {priority.value}: {validated_id!r}."
            )

        entered_dt = ensure_aware_datetime(entered_at, "entered_at")
        if (
            current_ticket.queue_entered_at is not None
            and entered_dt < current_ticket.queue_entered_at
        ):
            raise ValueError(
                "Waktu entered_at baru tidak boleh lebih awal dari "
                "queue_entered_at sebelumnya."
            )

        new_description = (
            current_ticket.description
            if description is None
            else validate_non_empty_str(description, "description")
        )
        new_aging_dt = self._resolve_aging_start(
            current_ticket,
            entered_dt,
            reset_aging=reset_aging,
            aging_started_at=aging_started_at,
        )
        new_seq, next_seq_after = self._resolve_new_entry_seq(
            current_ticket.entry_seq, entry_seq
        )

        updated_ticket = current_ticket.copy(
            description=new_description,
            queue_entered_at=entered_dt,
            aging_started_at=new_aging_dt,
            entry_seq=new_seq,
            version=(
                current_ticket.version + 1
                if increment_version
                else current_ticket.version
            ),
            estimated_wait=None if clear_estimated_wait else current_ticket.estimated_wait,
        )

        self._heaps[priority].remove(validated_id)
        if current_ticket.entry_seq is not None:
            self._active_entry_seqs.discard(current_ticket.entry_seq)

        self._heaps[priority].insert(updated_ticket)
        self._active_entry_seqs.add(new_seq)
        self._next_entry_seq = next_seq_after
        return updated_ticket.copy()

    def update_estimated_wait(
        self,
        ticket_id: Identifier,
        estimated_wait: int | None,
    ) -> Ticket:
        """Memperbarui ``estimated_wait`` tiket tanpa mengubah posisi antrean.

        Raises:
            KeyError: Jika ``ticket_id`` tidak ditemukan di dalam antrean.
            ValueError: Jika ``ticket_id`` atau ``estimated_wait`` tidak valid.
        """
        validated_id = validate_identifier(ticket_id, "ticket_id")
        priority = self._ticket_priorities.get(validated_id)
        if priority is None:
            raise KeyError(
                f"Tiket tidak ditemukan di dalam PriorityQueue: {validated_id!r}."
            )

        current_ticket = self._heaps[priority].get(validated_id)
        if current_ticket is None:
            raise KeyError(
                f"Tiket tidak ditemukan di dalam heap {priority.value}: {validated_id!r}."
            )

        validated_wait = (
            None
            if estimated_wait is None
            else validate_int(estimated_wait, "estimated_wait", min_value=0)
        )
        updated = current_ticket.copy(estimated_wait=validated_wait)
        self._heaps[priority].update(validated_id, updated)
        return updated.copy()

    def heapify(self, tickets: Iterable[Ticket] | None = None) -> None:
        """Membangun ulang ketiga heap secara atomik dalam waktu $O(n)$.

        Jika ``tickets`` bernilai ``None``, masing-masing heap yang sudah ada
        di-heapify ulang di tempat. Jika ``tickets`` diberikan, seluruh validasi
        dan pengalokasian ``entry_seq`` (menggunakan dua lintasan agar nilai
        eksplisit dan otomatis tidak bentrok) dilakukan pada struktur sementara
        sebelum mengganti state internal.

        Raises:
            TypeError: Jika ada elemen yang bukan instance ``Ticket``.
            ValueError: Jika terdapat status non-``WAITING``, ``ticket_id``
                duplikat, atau ``entry_seq`` duplikat.
        """
        if tickets is None:
            for level in PRIORITY_EXECUTION_ORDER:
                self._heaps[level].heapify()
            return

        raw_tickets = list(tickets)
        seen_ids: set[Identifier] = set()
        seen_explicit_seqs: set[int] = set()
        max_explicit_seq = self._next_entry_seq - 1

        for ticket in raw_tickets:
            self._require_waiting_ticket(ticket)
            if ticket.ticket_id in seen_ids:
                raise ValueError(
                    f"Duplikasi ticket_id saat heapify: {ticket.ticket_id!r}."
                )
            seen_ids.add(ticket.ticket_id)
            if ticket.entry_seq is not None:
                if ticket.entry_seq in seen_explicit_seqs:
                    raise ValueError(
                        f"Duplikasi entry_seq saat heapify: {ticket.entry_seq}."
                    )
                seen_explicit_seqs.add(ticket.entry_seq)
                if ticket.entry_seq > max_explicit_seq:
                    max_explicit_seq = ticket.entry_seq

        auto_seq = max(self._next_entry_seq, max_explicit_seq + 1)
        buckets: dict[Priority, list[Ticket]] = {
            priority: [] for priority in PRIORITY_EXECUTION_ORDER
        }
        new_ticket_priorities: dict[Identifier, Priority] = {}
        new_active_seqs: set[int] = set()

        for ticket in raw_tickets:
            if ticket.entry_seq is None:
                seq = auto_seq
                auto_seq += 1
            else:
                seq = ticket.entry_seq
            stored = ticket.copy(entry_seq=seq)
            priority = stored.current_priority
            buckets[priority].append(stored)
            new_ticket_priorities[stored.ticket_id] = priority
            new_active_seqs.add(seq)

        new_heaps: dict[Priority, BinaryMinHeap[Ticket]] = {}
        for level in PRIORITY_EXECUTION_ORDER:
            heap = _create_empty_heap()
            heap.heapify(buckets[level])
            new_heaps[level] = heap

        self._heaps = new_heaps
        self._ticket_priorities = new_ticket_priorities
        self._active_entry_seqs = new_active_seqs
        self._next_entry_seq = auto_seq

    def search_ticket(self, ticket_id: Identifier) -> Ticket | None:
        """Mencari tiket berdasarkan ID dalam waktu rata-rata $O(1)$.

        Returns:
            Salinan defensif ``Ticket`` jika ditemukan, atau ``None``.
        """
        if not _is_valid_lookup_id(ticket_id):
            return None
        priority = self._ticket_priorities.get(ticket_id)
        if priority is None:
            return None
        found = self._heaps[priority].get(ticket_id)
        return None if found is None else found.copy()

    def locate_ticket(self, ticket_id: Identifier) -> tuple[Priority, int] | None:
        """Mengembalikan posisi ``(prioritas, indeks_heap)`` secara $O(1)$ rata-rata."""
        if not _is_valid_lookup_id(ticket_id):
            return None
        priority = self._ticket_priorities.get(ticket_id)
        if priority is None:
            return None
        idx = self._heaps[priority].index_of(ticket_id)
        if idx is None:
            return None
        return (priority, idx)

    def get_priority(self, ticket_id: Identifier) -> Priority | None:
        """Mengembalikan tingkat prioritas tiket di antrean, atau ``None``."""
        if not _is_valid_lookup_id(ticket_id):
            return None
        return self._ticket_priorities.get(ticket_id)

    def contains(self, ticket_id: Identifier) -> bool:
        """Memeriksa keberadaan ``ticket_id`` di seluruh heap ($O(1)$ rata-rata)."""
        if not _is_valid_lookup_id(ticket_id):
            return False
        return ticket_id in self._ticket_priorities

    def size(self, priority: Priority | str | None = None) -> int:
        """Mengembalikan jumlah tiket menunggu secara global atau per prioritas."""
        if priority is not None:
            target = Priority.from_value(priority)
            return self._heaps[target].size()
        return len(self._ticket_priorities)

    def counts_by_priority(self) -> dict[Priority, int]:
        """Mengembalikan ringkasan jumlah tiket per tingkat prioritas."""
        return {
            level: self._heaps[level].size() for level in PRIORITY_EXECUTION_ORDER
        }

    def is_empty(self, priority: Priority | str | None = None) -> bool:
        """Mengembalikan ``True`` jika seluruh antrean atau tingkat tertentu kosong."""
        return self.size(priority) == 0

    def clear(self, *, reset_entry_seq: bool = False) -> None:
        """Mengosongkan ketiga heap dan indeks pencarian.

        Args:
            reset_entry_seq: Secara default ``False`` agar ``entry_seq`` baru
                tetap meningkat secara monotonik. Set ``True`` hanya saat
                mengulang pengujian dari awal.
        """
        validate_bool(reset_entry_seq, "reset_entry_seq")
        for level in PRIORITY_EXECUTION_ORDER:
            self._heaps[level].clear()
        self._ticket_priorities.clear()
        self._active_entry_seqs.clear()
        if reset_entry_seq:
            self._next_entry_seq = 1

    def clone(self) -> PriorityQueue:
        """Membuat salinan penuh non-destruktif beserta seluruh tiket ($O(n)$)."""
        cloned = PriorityQueue(initial_entry_seq=self._next_entry_seq)
        cloned._heaps = {
            level: self._heaps[level].clone(item_copier=lambda t: t.copy())
            for level in PRIORITY_EXECUTION_ORDER
        }
        cloned._ticket_priorities = dict(self._ticket_priorities)
        cloned._active_entry_seqs = set(self._active_entry_seqs)
        cloned._next_entry_seq = self._next_entry_seq
        return cloned

    def heap_array(self, priority: Priority | str) -> list[Ticket]:
        """Mengembalikan salinan larik fisik heap tertentu untuk visualisasi."""
        target = Priority.from_value(priority)
        return [ticket.copy() for ticket in self._heaps[target].to_array()]

    def heap_position_map(self, priority: Priority | str) -> dict[Identifier, int]:
        """Mengembalikan salinan peta posisi ``{ticket_id: index}`` satu heap."""
        target = Priority.from_value(priority)
        return dict(self._heaps[target].position_map())

    def position_map(self) -> dict[Identifier, tuple[Priority, int]]:
        """Mengembalikan salinan peta posisi gabungan ``{ticket_id: (tingkat, indeks)}``."""
        combined: dict[Identifier, tuple[Priority, int]] = {}
        for level in PRIORITY_EXECUTION_ORDER:
            for tid, idx in self._heaps[level].position_map().items():
                combined[tid] = (level, idx)
        return combined

    def to_ordered_list(
        self,
        priority: Priority | str | None = None,
    ) -> list[Ticket]:
        """Mengembalikan urutan layanan terurut dari salinan heap (non-destruktif).

        Args:
            priority: Jika diberikan, hanya mengembalikan urutan satu tingkat.
                Jika ``None``, menggabungkan ``HIGH``, lalu ``MEDIUM``, lalu ``LOW``.
        """
        if priority is not None:
            target = Priority.from_value(priority)
            return [t.copy() for t in self._heaps[target].to_sorted_list()]

        ordered: list[Ticket] = []
        for level in PRIORITY_EXECUTION_ORDER:
            ordered.extend(t.copy() for t in self._heaps[level].to_sorted_list())
        return ordered

    def iter_tickets(self, priority: Priority | str | None = None) -> Iterator[Ticket]:
        """Melakukan iterasi salinan tiket tanpa mengurutkan ulang ($O(n)$)."""
        levels = (
            (Priority.from_value(priority),)
            if priority is not None
            else PRIORITY_EXECUTION_ORDER
        )
        for level in levels:
            for ticket in self._heaps[level].to_array():
                yield ticket.copy()

    def validate_invariants(self) -> bool:
        """Memverifikasi konsistensi ketiga heap, peta prioritas, dan ``entry_seq``."""
        seen_ids: set[Identifier] = set()
        seen_seqs: set[int] = set()
        total = 0

        for level in PRIORITY_EXECUTION_ORDER:
            heap = self._heaps[level]
            if not heap.validate_invariants():
                return False
            for ticket in heap.to_array():
                if ticket.status is not TicketStatus.WAITING:
                    return False
                if ticket.current_priority is not level:
                    return False
                if self._ticket_priorities.get(ticket.ticket_id) is not level:
                    return False
                if ticket.ticket_id in seen_ids:
                    return False
                if ticket.entry_seq is None:
                    return False
                if (
                    ticket.entry_seq in seen_seqs
                    or ticket.entry_seq not in self._active_entry_seqs
                    or ticket.entry_seq >= self._next_entry_seq
                ):
                    return False
                seen_ids.add(ticket.ticket_id)
                seen_seqs.add(ticket.entry_seq)
                total += 1

        return (
            total == len(self._ticket_priorities)
            and total == len(self._active_entry_seqs)
        )

    @staticmethod
    def _require_waiting_ticket(ticket: Any) -> None:
        if not isinstance(ticket, Ticket):
            raise TypeError(
                f"Elemen PriorityQueue harus berupa Ticket, bukan {type(ticket).__name__}."
            )
        if ticket.status is not TicketStatus.WAITING:
            raise ValueError(
                f"Hanya tiket berstatus WAITING yang boleh masuk antrean, "
                f"bukan {ticket.status.value}."
            )

    @staticmethod
    def _resolve_aging_start(
        current_ticket: Ticket,
        entered_dt: datetime,
        *,
        reset_aging: bool,
        aging_started_at: datetime | str | None,
    ) -> datetime | None:
        if reset_aging:
            return (
                entered_dt
                if aging_started_at is None
                else ensure_aware_datetime(aging_started_at, "aging_started_at")
            )
        if aging_started_at is not None:
            raise ValueError(
                "Parameter aging_started_at tidak boleh diisi jika reset_aging=False."
            )
        return current_ticket.aging_started_at

    def _resolve_new_entry_seq(
        self,
        current_seq: int | None,
        requested_seq: int | None,
    ) -> tuple[int, int]:
        if requested_seq is None:
            return (self._next_entry_seq, self._next_entry_seq + 1)

        validated_seq = validate_int(requested_seq, "entry_seq", min_value=0)
        if validated_seq != current_seq and validated_seq in self._active_entry_seqs:
            raise ValueError(
                f"Duplikasi entry_seq di dalam PriorityQueue: {validated_seq}."
            )
        return (validated_seq, max(self._next_entry_seq, validated_seq + 1))

    def __len__(self) -> int:
        return len(self._ticket_priorities)

    def __bool__(self) -> bool:
        return bool(self._ticket_priorities)

    def __contains__(self, ticket_id: object) -> bool:
        return self.contains(ticket_id)  # type: ignore[arg-type]

    def __repr__(self) -> str:
        counts = ", ".join(
            f"{level.value}={self._heaps[level].size()}"
            for level in PRIORITY_EXECUTION_ORDER
        )
        return f"PriorityQueue({counts}, next_entry_seq={self._next_entry_seq})"


__all__ = ["PriorityQueue"]