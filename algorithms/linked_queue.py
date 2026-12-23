"""Implementasi manual Queue (FIFO) berbasis singly linked list.

Struktur ini disediakan sebagai antrean FIFO murni untuk pembandingan
terhadap Priority Queue berbasis Binary Min-Heap tanpa menggunakan
``collections.deque``, ``queue.Queue``, atau ``list`` sebagai penyangga.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, Generic, TypeVar

from algorithms.models import EMPTY

T = TypeVar("T")


class _QueueNode(Generic[T]):
    """Simpul tunggal dalam singly linked list milik ``LinkedQueue``."""

    __slots__ = ("value", "next")

    def __init__(self, value: T, next_node: _QueueNode[T] | None = None) -> None:
        self.value: T = value
        self.next: _QueueNode[T] | None = next_node


class LinkedQueue(Generic[T]):
    """Queue FIFO manual dengan pointer ``head``, ``tail``, dan pencacah.

    Seluruh operasi dasar (``enqueue``, ``dequeue``, ``peek``, ``is_empty``,
    ``size``) berjalan dalam waktu $O(1)$ dengan penggunaan ruang total $O(n)$.
    """

    def __init__(self, items: Iterable[T] | None = None) -> None:
        """Membuat antrean kosong atau mengisinya berurutan dari ``items``.

        Args:
            items: Kumpulan elemen awal (opsional) yang dimasukkan dari depan
                ke belakang mengikuti urutan iterasi.
        """
        self._head: _QueueNode[T] | None = None
        self._tail: _QueueNode[T] | None = None
        self._count: int = 0

        if items is not None:
            for item in items:
                self.enqueue(item)

    def enqueue(self, value: T) -> None:
        """Menambahkan satu elemen ke ekor antrean dalam waktu $O(1)$.

        Args:
            value: Elemen yang akan dimasukkan. Tidak boleh berupa sentinel
                ``EMPTY`` agar status antrean kosong tetap tidak ambigu.

        Raises:
            ValueError: Jika ``value`` adalah sentinel ``EMPTY``.
        """
        if value is EMPTY:
            raise ValueError(
                "Sentinel EMPTY tidak boleh dimasukkan sebagai elemen antrean."
            )

        node = _QueueNode(value)
        if self._tail is None:
            self._head = node
        else:
            self._tail.next = node
        self._tail = node
        self._count += 1

    def dequeue(self) -> T | Any:
        """Mengeluarkan dan mengembalikan elemen terdepan dalam waktu $O(1)$.

        Returns:
            Elemen terdepan, atau sentinel ``EMPTY`` jika antrean kosong.
        """
        if self._count == 0 or self._head is None:
            return EMPTY

        node = self._head
        value = node.value
        self._head = node.next
        node.next = None
        self._count -= 1

        if self._count == 0:
            self._tail = None

        return value

    def peek(self) -> T | Any:
        """Melihat elemen terdepan tanpa mengeluarkannya dalam waktu $O(1)$.

        Returns:
            Elemen terdepan, atau sentinel ``EMPTY`` jika antrean kosong.
        """
        if self._count == 0 or self._head is None:
            return EMPTY
        return self._head.value

    def is_empty(self) -> bool:
        """Mengembalikan ``True`` jika antrean tidak memiliki elemen."""
        return self._count == 0

    def size(self) -> int:
        """Mengembalikan jumlah elemen yang sedang berada di dalam antrean."""
        return self._count

    def clear(self) -> None:
        """Mengosongkan antrean dan melepaskan seluruh referensi simpul."""
        self._head = None
        self._tail = None
        self._count = 0

    def to_list(self) -> list[T]:
        """Mengembalikan salinan elemen dari kepala ke ekor tanpa mutasi."""
        return list(self)

    def copy(self) -> LinkedQueue[T]:
        """Membuat salinan dangkal antrean baru dengan urutan FIFO yang sama."""
        cloned: LinkedQueue[T] = LinkedQueue()
        current = self._head
        while current is not None:
            cloned.enqueue(current.value)
            current = current.next
        return cloned

    def __len__(self) -> int:
        return self._count

    def __bool__(self) -> bool:
        return self._count > 0

    def __iter__(self) -> Iterator[T]:
        current = self._head
        while current is not None:
            yield current.value
            current = current.next

    def __repr__(self) -> str:
        return f"LinkedQueue(size={self._count}, items={self.to_list()!r})"


__all__ = ["LinkedQueue"]