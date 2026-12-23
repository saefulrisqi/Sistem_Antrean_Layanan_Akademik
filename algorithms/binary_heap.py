"""Implementasi manual Binary Min-Heap generik dengan indeks hash map posisi.

Modul ini sengaja tidak menggunakan ``heapq`` atau ``queue.PriorityQueue``.
Seluruh operasi ``sift_up`` dan ``sift_down`` dijalankan secara iteratif
dengan indeks larik berbasis nol dan pembaruan peta posisi pada setiap swap.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from typing import Any, Generic, TypeVar

from algorithms.models import EMPTY

T = TypeVar("T")


def _identity(value: Any) -> Any:
    """Fungsi identitas bawaan untuk ``key_func`` maupun ``id_func``."""
    return value


def _validate_item_id(item_id: Any) -> Hashable:
    """Memvalidasi bahwa ID elemen dapat di-hash dan bukan nilai terlarang.

    Tipe ``bool`` ditolak karena di Python ``bool`` adalah subkelas ``int``
    sehingga ``True`` dapat bertabrakan dengan ID ``1`` di dalam dictionary.
    """
    if item_id is None or item_id is EMPTY:
        raise ValueError("ID elemen heap tidak boleh bernilai None atau EMPTY.")
    if isinstance(item_id, bool):
        raise ValueError("ID elemen heap tidak boleh bertipe bool.")
    try:
        hash(item_id)
    except TypeError as exc:
        raise ValueError(
            f"ID elemen heap harus hashable, bukan {type(item_id).__name__}."
        ) from exc
    return item_id


def _is_valid_lookup_id(item_id: Any) -> bool:
    """Pemeriksaan aman untuk operasi baca (``contains``, ``get``, ``index_of``)."""
    if item_id is None or item_id is EMPTY or isinstance(item_id, bool):
        return False
    try:
        hash(item_id)
    except TypeError:
        return False
    return True


def _swap_entries(
    i: int,
    j: int,
    data: list[T],
    keys: list[Any],
    ids: list[Hashable],
    positions: dict[Hashable, int],
) -> None:
    """Menukar dua elemen sekaligus memperbarui kedua entri peta posisi."""
    if i == j:
        return
    data[i], data[j] = data[j], data[i]
    keys[i], keys[j] = keys[j], keys[i]
    ids[i], ids[j] = ids[j], ids[i]
    positions[ids[i]] = i
    positions[ids[j]] = j


def _sift_up_at(
    index: int,
    data: list[T],
    keys: list[Any],
    ids: list[Hashable],
    positions: dict[Hashable, int],
) -> None:
    """Menaikkan elemen ke atas secara iteratif sampai sifat min-heap terpenuhi."""
    i = index
    while i > 0:
        parent = (i - 1) // 2
        if keys[i] < keys[parent]:
            _swap_entries(i, parent, data, keys, ids, positions)
            i = parent
        else:
            break


def _sift_down_at(
    index: int,
    data: list[T],
    keys: list[Any],
    ids: list[Hashable],
    positions: dict[Hashable, int],
) -> None:
    """Menurunkan elemen ke anak terkecil secara iteratif."""
    i = index
    n = len(data)
    while True:
        left = 2 * i + 1
        if left >= n:
            break
        right = left + 1
        smallest = left
        if right < n and keys[right] < keys[left]:
            smallest = right
        if keys[smallest] < keys[i]:
            _swap_entries(i, smallest, data, keys, ids, positions)
            i = smallest
        else:
            break


class BinaryMinHeap(Generic[T]):
    """Binary Min-Heap manual berbasis larik 0-based dan hash map posisi.

    Kunci pengurutan di-cache di ``_keys`` dan ID di-cache di ``_ids`` agar
    pertukaran dan pembaruan posisi berjalan dalam waktu $O(1)$ tanpa
    memanggil ulang fungsi ekstraksi pada setiap langkah sift.

    Catatan:
        Jangan memutasi atribut kunci elemen di tempat tanpa memanggil
        ``update()`` atau ``heapify()``.
    """

    def __init__(
        self,
        key_func: Callable[[T], Any] | None = None,
        id_func: Callable[[T], Hashable] | None = None,
        items: Iterable[T] | None = None,
    ) -> None:
        """Membuat min-heap kosong atau membangunnya dalam waktu $O(n)$.

        Args:
            key_func: Fungsi pengambil kunci pembanding (lebih kecil lebih dulu).
                Jika ``None``, elemen itu sendiri dipakai sebagai kunci.
            id_func: Fungsi pengambil ID unik yang hashable per elemen.
                Jika ``None``, elemen itu sendiri dipakai sebagai ID.
            items: Kumpulan elemen awal opsional yang di-heapify sekaligus.

        Raises:
            TypeError: Jika ``key_func`` atau ``id_func`` tidak callable.
            ValueError: Jika ``items`` mengandung ``EMPTY``, ID tidak valid,
                atau duplikasi ID.
        """
        if key_func is not None and not callable(key_func):
            raise TypeError("key_func harus berupa callable atau None.")
        if id_func is not None and not callable(id_func):
            raise TypeError("id_func harus berupa callable atau None.")

        self._key_func: Callable[[T], Any] = key_func or _identity
        self._id_func: Callable[[T], Hashable] = id_func or _identity
        self._data: list[T] = []
        self._keys: list[Any] = []
        self._ids: list[Hashable] = []
        self._positions: dict[Hashable, int] = {}

        if items is not None:
            self.heapify(items)

    def insert(self, item: T) -> None:
        """Menambahkan elemen baru ke heap dalam waktu $O(\\log n)$.

        Raises:
            ValueError: Jika ``item`` adalah ``EMPTY``, ID tidak valid, atau ID
                sudah ada di dalam heap.
            TypeError: Jika kunci elemen tidak dapat dibandingkan dengan kunci
                induknya di dalam heap.
        """
        if item is EMPTY:
            raise ValueError(
                "Sentinel EMPTY tidak boleh dimasukkan sebagai elemen heap."
            )

        item_id = _validate_item_id(self._id_func(item))
        if item_id in self._positions:
            raise ValueError(f"Duplikasi ID di dalam heap: {item_id!r}.")

        item_key = self._key_func(item)
        if self._keys:
            parent_idx = (len(self._keys) - 1) // 2
            # Uji kompatibilitas tipe sebelum memutasi state internal.
            _ = item_key < self._keys[parent_idx]

        new_idx = len(self._data)
        self._data.append(item)
        self._keys.append(item_key)
        self._ids.append(item_id)
        self._positions[item_id] = new_idx
        _sift_up_at(new_idx, self._data, self._keys, self._ids, self._positions)

    def peek(self) -> T | Any:
        """Mengembalikan elemen minimum (akar) tanpa menghapusnya ($O(1)$).

        Returns:
            Elemen minimum, atau sentinel ``EMPTY`` jika heap kosong.
        """
        if not self._data:
            return EMPTY
        return self._data[0]

    def extract_min(self) -> T | Any:
        """Mengambil dan menghapus elemen minimum dalam waktu $O(\\log n)$.

        Mengikuti rancangan QDEMIC, ``extract_min`` menyimpan ID akar lalu
        mendelegasikan penghapusan serta penyeimbangan ke ``remove()``.

        Returns:
            Elemen minimum, atau sentinel ``EMPTY`` jika heap kosong.
        """
        if not self._data:
            return EMPTY
        root_id = self._ids[0]
        return self.remove(root_id)

    def remove(self, item_id: Hashable) -> T | Any:
        """Menghapus elemen berdasarkan ID dalam waktu $O(\\log n)$.

        Args:
            item_id: ID unik elemen yang ingin dihapus.

        Returns:
            Elemen yang dihapus, atau sentinel ``EMPTY`` jika ID tidak ada.

        Raises:
            ValueError: Jika ``item_id`` bernilai ``None``, ``EMPTY``, ``bool``,
                atau tidak hashable.
        """
        validated_id = _validate_item_id(item_id)
        idx = self._positions.get(validated_id)
        if idx is None:
            return EMPTY

        last_idx = len(self._data) - 1
        removed = self._data[idx]

        if idx == last_idx:
            self._data.pop()
            self._keys.pop()
            self._ids.pop()
            del self._positions[validated_id]
            return removed

        _swap_entries(
            idx, last_idx, self._data, self._keys, self._ids, self._positions
        )
        self._data.pop()
        self._keys.pop()
        self._ids.pop()
        del self._positions[validated_id]

        if idx > 0 and self._keys[idx] < self._keys[(idx - 1) // 2]:
            _sift_up_at(idx, self._data, self._keys, self._ids, self._positions)
        else:
            _sift_down_at(idx, self._data, self._keys, self._ids, self._positions)

        return removed

    def update(self, item_id: Hashable, new_item: T) -> T:
        """Memperbarui elemen dengan ID yang sama lalu menyeimbangkan ($O(\\log n)$).

        Args:
            item_id: ID elemen yang sudah berada di heap.
            new_item: Nilai pengganti dengan ID yang sama.

        Returns:
            Elemen lama sebelum digantikan.

        Raises:
            ValueError: Jika ``item_id`` tidak valid, ``new_item`` adalah
                ``EMPTY``, atau ID ``new_item`` berbeda dari ``item_id``.
            KeyError: Jika ``item_id`` tidak ditemukan di dalam heap.
            TypeError: Jika kunci baru tidak dapat dibandingkan dengan kunci
                tetangga di dalam heap.
        """
        validated_id = _validate_item_id(item_id)
        idx = self._positions.get(validated_id)
        if idx is None:
            raise KeyError(f"ID tidak ditemukan di dalam heap: {validated_id!r}.")

        if new_item is EMPTY:
            raise ValueError(
                "Sentinel EMPTY tidak boleh menggantikan elemen heap."
            )

        new_id = _validate_item_id(self._id_func(new_item))
        if new_id != validated_id:
            raise ValueError(
                f"ID elemen pengganti ({new_id!r}) harus sama dengan "
                f"item_id ({validated_id!r})."
            )

        new_key = self._key_func(new_item)
        if idx > 0:
            _ = new_key < self._keys[(idx - 1) // 2]
        elif len(self._keys) > 1:
            _ = self._keys[1] < new_key

        old_item = self._data[idx]
        self._data[idx] = new_item
        self._keys[idx] = new_key
        self._ids[idx] = new_id

        if idx > 0 and self._keys[idx] < self._keys[(idx - 1) // 2]:
            _sift_up_at(idx, self._data, self._keys, self._ids, self._positions)
        else:
            _sift_down_at(idx, self._data, self._keys, self._ids, self._positions)

        return old_item

    def heapify(self, items: Iterable[T] | None = None) -> None:
        """Membangun ulang heap secara bottom-up dalam waktu $O(n)$.

        Jika ``items`` diberikan, validasi dan pembangunan dilakukan pada
        struktur sementara terlebih dahulu sehingga heap lama tetap utuh bila
        terjadi error validasi atau perbandingan kunci. Jika ``items`` bernilai
        ``None``, elemen yang sudah ada akan dihitung ulang kuncinya dan
        di-heapify ulang di tempat.

        Raises:
            ValueError: Jika ditemukan ``EMPTY``, ID tidak valid, atau duplikat.
            TypeError: Jika terdapat kunci yang tidak saling dapat dibandingkan.
        """
        source: Iterable[T] = self._data if items is None else items

        new_data: list[T] = []
        new_keys: list[Any] = []
        new_ids: list[Hashable] = []
        new_positions: dict[Hashable, int] = {}

        for item in source:
            if item is EMPTY:
                raise ValueError(
                    "Sentinel EMPTY tidak boleh berada di dalam heap."
                )
            item_id = _validate_item_id(self._id_func(item))
            if item_id in new_positions:
                raise ValueError(f"Duplikasi ID di dalam heap: {item_id!r}.")
            item_key = self._key_func(item)
            new_positions[item_id] = len(new_data)
            new_data.append(item)
            new_keys.append(item_key)
            new_ids.append(item_id)

        last_parent = (len(new_data) - 2) // 2
        for i in range(last_parent, -1, -1):
            _sift_down_at(i, new_data, new_keys, new_ids, new_positions)

        self._data = new_data
        self._keys = new_keys
        self._ids = new_ids
        self._positions = new_positions

    def get(self, item_id: Hashable, default: Any = None) -> T | Any:
        """Mengambil elemen berdasarkan ID dalam waktu rata-rata $O(1)$."""
        if not _is_valid_lookup_id(item_id):
            return default
        idx = self._positions.get(item_id)
        if idx is None:
            return default
        return self._data[idx]

    def contains(self, item_id: Hashable) -> bool:
        """Memeriksa keberadaan ID di dalam heap dalam waktu rata-rata $O(1)$."""
        if not _is_valid_lookup_id(item_id):
            return False
        return item_id in self._positions

    def index_of(self, item_id: Hashable) -> int | None:
        """Mengembalikan indeks 0-based elemen di larik heap, atau ``None``."""
        if not _is_valid_lookup_id(item_id):
            return None
        return self._positions.get(item_id)

    def is_empty(self) -> bool:
        """Mengembalikan ``True`` jika heap tidak memiliki elemen."""
        return len(self._data) == 0

    def size(self) -> int:
        """Mengembalikan jumlah elemen yang sedang tersimpan."""
        return len(self._data)

    def clear(self) -> None:
        """Mengosongkan larik heap beserta peta posisi."""
        self._data.clear()
        self._keys.clear()
        self._ids.clear()
        self._positions.clear()

    def clone(
        self,
        *,
        item_copier: Callable[[T], T] | None = None,
    ) -> BinaryMinHeap[T]:
        """Menyalin struktur heap secara non-destruktif dalam waktu $O(n)$.

        Args:
            item_copier: Fungsi opsional untuk menyalin tiap item (misalnya
                ``lambda t: t.copy()``) agar mutasi pada salinan tidak
                memengaruhi heap asli.
        """
        if item_copier is not None and not callable(item_copier):
            raise TypeError("item_copier harus berupa callable atau None.")

        cloned: BinaryMinHeap[T] = BinaryMinHeap(
            key_func=self._key_func,
            id_func=self._id_func,
        )
        cloned._data = (
            list(self._data)
            if item_copier is None
            else [item_copier(item) for item in self._data]
        )
        cloned._keys = list(self._keys)
        cloned._ids = list(self._ids)
        cloned._positions = dict(self._positions)
        return cloned

    def to_array(self) -> list[T]:
        """Mengembalikan salinan isi larik heap saat ini (tidak selalu terurut)."""
        return list(self._data)

    def position_map(self) -> dict[Hashable, int]:
        """Mengembalikan salinan peta posisi ``{item_id: index}``."""
        return dict(self._positions)

    def to_sorted_list(self) -> list[T]:
        """Mengekstrak seluruh elemen terurut melalui salinan heap ($O(n \\log n)$)."""
        cloned = self.clone()
        result: list[T] = []
        while not cloned.is_empty():
            item = cloned.extract_min()
            if item is not EMPTY:
                result.append(item)
        return result

    def validate_invariants(self) -> bool:
        """Memvalidasi konsistensi sifat min-heap, cache kunci, dan peta posisi."""
        n = len(self._data)
        if not (len(self._keys) == n and len(self._ids) == n and len(self._positions) == n):
            return False

        for i in range(n):
            item = self._data[i]
            item_id = self._ids[i]
            if self._positions.get(item_id) != i:
                return False
            if self._id_func(item) != item_id:
                return False
            if self._keys[i] != self._key_func(item):
                return False
            if i > 0:
                parent = (i - 1) // 2
                if self._keys[i] < self._keys[parent]:
                    return False

        return True

    def __len__(self) -> int:
        return len(self._data)

    def __bool__(self) -> bool:
        return bool(self._data)

    def __contains__(self, item_id: object) -> bool:
        return self.contains(item_id)  # type: ignore[arg-type]

    def __repr__(self) -> str:
        return f"BinaryMinHeap(size={len(self._data)}, array={self._data!r})"


__all__ = ["BinaryMinHeap"]