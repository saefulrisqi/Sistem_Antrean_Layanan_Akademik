"""Serializer visualisasi struktur data dan perbandingan algoritma QDEMIC.

Seluruh fungsi pada modul ini bersifat non-destruktif (tidak memutasi antrean,
heap, penjadwal, maupun riwayat Aging) dan hanya mengandalkan API publik
masing-masing modul. Keluaran berupa struktur dict/list yang langsung dapat
dikonversi ke JSON untuk dashboard frontend dan demo algoritma.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from enum import Enum
import json
import math
from typing import Any

from algorithms.aging import AgingManager
from algorithms.binary_heap import BinaryMinHeap
from algorithms.enums import PRIORITY_EXECUTION_ORDER, Priority
from algorithms.linked_queue import LinkedQueue
from algorithms.models import (
    DispatchProposal,
    EMPTY,
    PromotionEvent,
    Ticket,
    ensure_aware_datetime,
    format_iso_datetime,
    validate_bool,
    validate_non_empty_str,
)
from algorithms.multi_server_scheduler import MultiServerScheduler
from algorithms.priority_queue import PriorityQueue


def _is_finite_number(value: Any) -> bool:
    """Memeriksa angka ``int``/``float`` terbatas (menolak ``bool``, ``NaN``, ``inf``)."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _make_json_safe(value: Any, *, include_internal: bool = True) -> Any:
    """Mengonversi nilai Python umum atau model QDEMIC ke tipe JSON-safe."""
    if value is EMPTY:
        return "EMPTY"
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Nilai float non-finite tidak dapat diserialisasi: {value!r}.")
        return value
    if isinstance(value, datetime):
        return (
            format_iso_datetime(value, to_wib=True)
            if value.tzinfo is not None and value.utcoffset() is not None
            else value.isoformat()
        )
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, Enum):
        return _make_json_safe(value.value, include_internal=include_internal)
    if isinstance(value, Ticket):
        return value.to_dict(include_internal=include_internal)
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return _make_json_safe(value.to_dict(), include_internal=include_internal)
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _make_json_safe(
                getattr(value, field.name), include_internal=include_internal
            )
            for field in fields(value)
        }
    if isinstance(value, Mapping):
        return {
            str(k): _make_json_safe(v, include_internal=include_internal)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [
            _make_json_safe(item, include_internal=include_internal)
            for item in value
        ]
    return repr(value)


def _serialize_item(
    item: Any,
    *,
    item_serializer: Callable[[Any], Any] | None,
    include_internal: bool,
) -> Any:
    """Menserialisasi satu elemen struktur data dengan serializer opsional."""
    if item_serializer is not None:
        return _make_json_safe(item_serializer(item), include_internal=include_internal)
    return _make_json_safe(item, include_internal=include_internal)


def _default_item_key(
    item: Any,
    *,
    key_serializer: Callable[[Any], Any] | None,
) -> Any:
    """Mengekstrak representasi kunci visualisasi tanpa menyentuh atribut privat."""
    if key_serializer is not None:
        return _make_json_safe(key_serializer(item))
    if isinstance(item, Ticket):
        return [
            format_iso_datetime(item.queue_entered_at, to_wib=True),
            item.entry_seq,
        ]
    return None


def _build_heap_tree(nodes: list[dict[str, Any]], index: int) -> dict[str, Any] | None:
    """Membangun representasi pohon bersarang dari daftar simpul heap 0-based."""
    n = len(nodes)
    if index >= n:
        return None
    node = nodes[index]
    left = 2 * index + 1
    right = left + 1
    return {
        "index": node["index"],
        "id": node["id"],
        "key": node["key"],
        "value": node["value"],
        "left": _build_heap_tree(nodes, left) if left < n else None,
        "right": _build_heap_tree(nodes, right) if right < n else None,
    }


def _build_heap_payload(
    *,
    name: str,
    array: list[Any],
    pos_map: Mapping[Any, int],
    ordered_items: list[Any] | None,
    invariants_valid: bool,
    item_serializer: Callable[[Any], Any] | None,
    key_serializer: Callable[[Any], Any] | None,
    include_internal: bool,
) -> dict[str, Any]:
    """Menyusun payload visualisasi seragam untuk satu Binary Min-Heap."""
    n = len(array)
    index_to_id: dict[int, Any] = {idx: item_id for item_id, idx in pos_map.items()}

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    position_entries: list[dict[str, Any]] = []

    for idx, item in enumerate(array):
        raw_id = index_to_id.get(idx)
        safe_id = _make_json_safe(raw_id, include_internal=include_internal)
        left = 2 * idx + 1
        right = left + 1

        nodes.append(
            {
                "index": idx,
                "id": safe_id,
                "depth": (idx + 1).bit_length() - 1,
                "parent_index": (idx - 1) // 2 if idx > 0 else None,
                "left_child_index": left if left < n else None,
                "right_child_index": right if right < n else None,
                "is_root": idx == 0,
                "is_leaf": left >= n,
                "key": _default_item_key(item, key_serializer=key_serializer),
                "value": _serialize_item(
                    item,
                    item_serializer=item_serializer,
                    include_internal=include_internal,
                ),
            }
        )
        position_entries.append({"item_id": safe_id, "index": idx})

        if left < n:
            edges.append({"from_index": idx, "to_index": left, "side": "left"})
        if right < n:
            edges.append({"from_index": idx, "to_index": right, "side": "right"})

    payload: dict[str, Any] = {
        "name": name,
        "structure": "binary_min_heap",
        "size": n,
        "is_empty": n == 0,
        "invariants_valid": invariants_valid,
        "root": nodes[0] if nodes else None,
        "array": nodes,
        "edges": edges,
        "tree": _build_heap_tree(nodes, 0) if nodes else None,
        "position_entries": position_entries,
        "position_map": {str(entry["item_id"]): entry["index"] for entry in position_entries},
    }

    if ordered_items is not None:
        payload["ordered_view"] = [
            _serialize_item(
                item,
                item_serializer=item_serializer,
                include_internal=include_internal,
            )
            for item in ordered_items
        ]
    return payload


def serialize_linked_queue(
    queue: LinkedQueue[Any],
    *,
    name: str = "fifo_queue",
    item_serializer: Callable[[Any], Any] | None = None,
    include_internal: bool = True,
) -> dict[str, Any]:
    """Menserialisasi ``LinkedQueue`` (FIFO) menjadi payload visualisasi JSON-safe.

    Args:
        queue: Instance ``LinkedQueue`` yang akan divisualisasikan.
        name: Nama label struktur untuk tampilan frontend.
        item_serializer: Fungsi konversi opsional untuk setiap elemen.
        include_internal: Sertakan atribut internal bila elemen adalah ``Ticket``.
    """
    if not isinstance(queue, LinkedQueue):
        raise TypeError(
            f"queue harus berupa instance LinkedQueue, bukan {type(queue).__name__}."
        )
    if item_serializer is not None and not callable(item_serializer):
        raise TypeError("item_serializer harus berupa callable atau None.")
    label = validate_non_empty_str(name, "name")
    validate_bool(include_internal, "include_internal")

    raw_items = queue.to_list()
    count = len(raw_items)
    serialized_items = [
        _serialize_item(
            item,
            item_serializer=item_serializer,
            include_internal=include_internal,
        )
        for item in raw_items
    ]
    nodes = [
        {
            "position": idx,
            "value": value,
            "next_position": idx + 1 if idx + 1 < count else None,
            "is_head": idx == 0,
            "is_tail": idx == count - 1,
        }
        for idx, value in enumerate(serialized_items)
    ]

    return {
        "name": label,
        "structure": "linked_queue",
        "size": count,
        "is_empty": count == 0,
        "head": serialized_items[0] if count > 0 else None,
        "tail": serialized_items[-1] if count > 0 else None,
        "nodes": nodes,
        "items": serialized_items,
    }


def serialize_binary_heap(
    heap: BinaryMinHeap[Any],
    *,
    name: str = "min_heap",
    item_serializer: Callable[[Any], Any] | None = None,
    key_serializer: Callable[[Any], Any] | None = None,
    include_ordered: bool = True,
    include_internal: bool = True,
) -> dict[str, Any]:
    """Menserialisasi satu ``BinaryMinHeap`` beserta larik, peta posisi, dan pohon.

    Jika ``include_ordered=True``, urutan terurut diekstrak dari salinan
    non-destruktif sehingga struktur heap asli tidak pernah berubah.
    """
    if not isinstance(heap, BinaryMinHeap):
        raise TypeError(
            f"heap harus berupa instance BinaryMinHeap, bukan {type(heap).__name__}."
        )
    if item_serializer is not None and not callable(item_serializer):
        raise TypeError("item_serializer harus berupa callable atau None.")
    if key_serializer is not None and not callable(key_serializer):
        raise TypeError("key_serializer harus berupa callable atau None.")
    label = validate_non_empty_str(name, "name")
    validate_bool(include_ordered, "include_ordered")
    validate_bool(include_internal, "include_internal")

    ordered_items = heap.to_sorted_list() if include_ordered else None
    return _build_heap_payload(
        name=label,
        array=heap.to_array(),
        pos_map=heap.position_map(),
        ordered_items=ordered_items,
        invariants_valid=heap.validate_invariants(),
        item_serializer=item_serializer,
        key_serializer=key_serializer,
        include_internal=include_internal,
    )


def serialize_priority_queue(
    queue: PriorityQueue,
    *,
    name: str = "priority_queue",
    include_ordered: bool = True,
    include_internal: bool = True,
) -> dict[str, Any]:
    """Menserialisasi ``PriorityQueue`` (tiga heap terpisah) ke format JSON-safe.

    ``heaps[priority]["array"]`` menampilkan posisi fisik heap (tidak selalu
    terurut penuh), sedangkan ``ordered_view`` menampilkan urutan layanan
    terurut dari salinan.
    """
    if not isinstance(queue, PriorityQueue):
        raise TypeError(
            f"queue harus berupa instance PriorityQueue, bukan {type(queue).__name__}."
        )
    label = validate_non_empty_str(name, "name")
    validate_bool(include_ordered, "include_ordered")
    validate_bool(include_internal, "include_internal")

    counts = queue.counts_by_priority()
    heaps_payload: dict[str, dict[str, Any]] = {}
    combined_positions: list[dict[str, Any]] = []

    for priority in PRIORITY_EXECUTION_ORDER:
        array = queue.heap_array(priority)
        pos_map = queue.heap_position_map(priority)
        ordered = queue.to_ordered_list(priority) if include_ordered else None
        heap_dict = _build_heap_payload(
            name=f"{label}_{priority.value}",
            array=array,
            pos_map=pos_map,
            ordered_items=ordered,
            invariants_valid=True,
            item_serializer=None,
            key_serializer=None,
            include_internal=include_internal,
        )
        heaps_payload[priority.value] = heap_dict
        for entry in heap_dict["position_entries"]:
            combined_positions.append(
                {
                    "ticket_id": entry["item_id"],
                    "priority": priority.value,
                    "index": entry["index"],
                }
            )

    invariants_ok = queue.validate_invariants()
    for heap_dict in heaps_payload.values():
        heap_dict["invariants_valid"] = invariants_ok

    payload: dict[str, Any] = {
        "name": label,
        "structure": "three_binary_min_heaps",
        "total_size": queue.size(),
        "is_empty": queue.is_empty(),
        "next_entry_seq": queue.next_entry_seq,
        "invariants_valid": invariants_ok,
        "counts_by_priority": {
            level.value: counts[level] for level in PRIORITY_EXECUTION_ORDER
        },
        "heaps": heaps_payload,
        "position_entries": combined_positions,
    }

    if include_ordered:
        payload["ordered_view"] = [
            ticket.to_dict(include_internal=include_internal)
            for ticket in queue.to_ordered_list()
        ]
    return payload


def _extract_position_lookup(
    snapshot: Mapping[str, Any],
) -> dict[tuple[bool, Any], dict[str, Any]] | None:
    """Mengekstrak peta posisi collision-free dari snapshot heap/priority queue."""
    entries = snapshot.get("position_entries")
    if not isinstance(entries, list):
        return None
    lookup: dict[tuple[bool, Any], dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        if "ticket_id" in entry:
            raw_id = entry["ticket_id"]
            location: dict[str, Any] = {
                "priority": entry.get("priority"),
                "index": entry.get("index"),
            }
        elif "item_id" in entry:
            raw_id = entry["item_id"]
            location = {"index": entry.get("index")}
        else:
            continue
        key = (isinstance(raw_id, str), raw_id)
        lookup[key] = {"id": raw_id, **location}
    return lookup


def capture_operation_diff(
    before_snapshot: Mapping[str, Any],
    after_snapshot: Mapping[str, Any],
    *,
    operation: str,
    selected_id: Any = None,
    reason: str | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Menyusun jejak visualisasi sebelum dan sesudah satu operasi struktur data.

    Mendukung snapshot dari ``serialize_priority_queue``, ``serialize_binary_heap``,
    maupun ``serialize_linked_queue``.
    """
    if not isinstance(before_snapshot, Mapping):
        raise TypeError(
            "before_snapshot harus berupa Mapping, "
            f"bukan {type(before_snapshot).__name__}."
        )
    if not isinstance(after_snapshot, Mapping):
        raise TypeError(
            "after_snapshot harus berupa Mapping, "
            f"bukan {type(after_snapshot).__name__}."
        )
    op_name = validate_non_empty_str(operation, "operation")
    normalized_reason = (
        None if reason is None else validate_non_empty_str(reason, "reason")
    )
    if metadata is not None and not isinstance(metadata, Mapping):
        raise TypeError(
            f"metadata harus berupa Mapping atau None, bukan {type(metadata).__name__}."
        )

    before_pos = _extract_position_lookup(before_snapshot)
    after_pos = _extract_position_lookup(after_snapshot)

    position_changes: dict[str, Any] | None = None
    if before_pos is not None and after_pos is not None:
        added: list[dict[str, Any]] = []
        removed: list[dict[str, Any]] = []
        moved: list[dict[str, Any]] = []
        unchanged_count = 0

        for key, before_entry in before_pos.items():
            if key not in after_pos:
                removed.append(before_entry)
            else:
                after_entry = after_pos[key]
                before_loc = {k: v for k, v in before_entry.items() if k != "id"}
                after_loc = {k: v for k, v in after_entry.items() if k != "id"}
                if before_loc != after_loc:
                    moved.append(
                        {
                            "id": before_entry["id"],
                            "from": before_loc,
                            "to": after_loc,
                        }
                    )
                else:
                    unchanged_count += 1

        for key, after_entry in after_pos.items():
            if key not in before_pos:
                added.append(after_entry)

        position_changes = {
            "added": added,
            "removed": removed,
            "moved": moved,
            "unchanged_count": unchanged_count,
        }

    return {
        "operation": op_name,
        "selected_id": _make_json_safe(selected_id),
        "reason": normalized_reason,
        "before": _make_json_safe(before_snapshot),
        "after": _make_json_safe(after_snapshot),
        "position_changes": position_changes,
        "metadata": _make_json_safe(metadata) if metadata is not None else {},
    }


def serialize_aging_events(
    events: Iterable[PromotionEvent],
) -> list[dict[str, Any]]:
    """Menserialisasi daftar ``PromotionEvent`` menjadi list dict JSON-safe."""
    if isinstance(events, (str, bytes)):
        raise ValueError("events tidak boleh berupa string atau bytes.")
    serialized: list[dict[str, Any]] = []
    for event in events:
        if not isinstance(event, PromotionEvent):
            raise TypeError(
                "Setiap elemen events harus berupa PromotionEvent, "
                f"bukan {type(event).__name__}."
            )
        serialized.append(event.to_dict())
    return serialized


def serialize_aging_state(
    queue: PriorityQueue,
    aging_manager: AgingManager,
    now: datetime | str,
    *,
    include_history: bool = True,
) -> dict[str, Any]:
    """Menserialisasi progres Aging seluruh tiket ``WAITING`` saat ``now``."""
    if not isinstance(queue, PriorityQueue):
        raise TypeError(
            f"queue harus berupa instance PriorityQueue, bukan {type(queue).__name__}."
        )
    if not isinstance(aging_manager, AgingManager):
        raise TypeError(
            "aging_manager harus berupa instance AgingManager, "
            f"bukan {type(aging_manager).__name__}."
        )
    validate_bool(include_history, "include_history")
    now_local = ensure_aware_datetime(now, "now", to_wib=False).astimezone(
        aging_manager.calendar.tz
    )
    threshold = float(aging_manager.threshold_minutes)

    items: list[dict[str, Any]] = []
    for ticket in queue.to_ordered_list():
        elapsed = aging_manager.elapsed_working_minutes(ticket, now_local)
        remaining = aging_manager.remaining_working_minutes(ticket, now_local)
        can_promote = ticket.current_priority.can_promote
        next_promo_iso: str | None = None
        if can_promote:
            try:
                next_promo = aging_manager.next_promotion_time(ticket)
            except ValueError:
                next_promo = None
            next_promo_iso = (
                None
                if next_promo is None
                else format_iso_datetime(next_promo, to_wib=False)
            )

        progress_ratio: float | None = None
        if can_promote and threshold > 0:
            progress_ratio = round(min(1.0, max(0.0, elapsed / threshold)), 4)

        items.append(
            {
                "ticket_id": ticket.ticket_id,
                "ticket_number": ticket.ticket_number,
                "initial_priority": ticket.initial_priority.value,
                "current_priority": ticket.current_priority.value,
                "was_promoted": ticket.current_priority is not ticket.initial_priority,
                "can_promote": can_promote,
                "aging_started_at": format_iso_datetime(
                    ticket.aging_started_at, to_wib=True
                ),
                "elapsed_working_minutes": round(elapsed, 4),
                "remaining_working_minutes": (
                    None if remaining is None else round(remaining, 4)
                ),
                "progress_ratio": progress_ratio,
                "next_promotion_time": next_promo_iso,
            }
        )

    return {
        "evaluated_at": format_iso_datetime(now_local, to_wib=False),
        "threshold_minutes": aging_manager.threshold_minutes,
        "tickets": items,
        "history": (
            serialize_aging_events(aging_manager.history())
            if include_history
            else []
        ),
    }


def serialize_dispatch_proposals(
    proposals: Iterable[DispatchProposal],
    *,
    scheduler: MultiServerScheduler | None = None,
) -> dict[str, Any]:
    """Menserialisasi langkah pemilihan agen AI untuk visualisasi penjadwalan."""
    if isinstance(proposals, (str, bytes)):
        raise ValueError("proposals tidak boleh berupa string atau bytes.")
    if scheduler is not None and not isinstance(scheduler, MultiServerScheduler):
        raise TypeError(
            "scheduler harus berupa instance MultiServerScheduler atau None, "
            f"bukan {type(scheduler).__name__}."
        )

    steps: list[dict[str, Any]] = []
    cross_help_count = 0
    for idx, proposal in enumerate(proposals, start=1):
        if not isinstance(proposal, DispatchProposal):
            raise TypeError(
                "Setiap elemen proposals harus berupa DispatchProposal, "
                f"bukan {type(proposal).__name__}."
            )
        if proposal.is_cross_priority_help:
            cross_help_count += 1
        steps.append({"step": idx, **proposal.to_dict()})

    payload: dict[str, Any] = {
        "total_proposals": len(steps),
        "cross_priority_help_count": cross_help_count,
        "proposals": steps,
    }
    if scheduler is not None:
        payload["capacity"] = scheduler.get_capacity_summary()
        payload["agents"] = [agent.to_dict() for agent in scheduler.list_agents()]
    return payload


def serialize_admin_queue_view(
    queue: PriorityQueue,
    *,
    aging_manager: AgingManager | None = None,
    scheduler: MultiServerScheduler | None = None,
    now: datetime | str | None = None,
    include_internal: bool = True,
) -> dict[str, Any]:
    """Menyusun tampilan gabungan antrean untuk endpoint ``GET /admin/queue``."""
    payload: dict[str, Any] = {
        "queue": serialize_priority_queue(
            queue,
            include_ordered=True,
            include_internal=include_internal,
        ),
    }
    if aging_manager is not None and now is not None:
        payload["aging"] = serialize_aging_state(
            queue, aging_manager, now, include_history=True
        )
    elif aging_manager is not None:
        payload["aging"] = {
            "evaluated_at": None,
            "threshold_minutes": aging_manager.threshold_minutes,
            "tickets": [],
            "history": serialize_aging_events(aging_manager.history()),
        }
    if scheduler is not None:
        payload["capacity"] = scheduler.get_capacity_summary()
        payload["agents"] = [agent.to_dict() for agent in scheduler.list_agents()]
    return payload


def _extract_ticket_rows(summary: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Mencari daftar baris hasil per tiket pada ringkasan simulasi."""
    for key in ("records", "timeline", "results"):
        candidate = summary.get(key)
        if isinstance(candidate, list):
            return [row for row in candidate if isinstance(row, Mapping)]
    return []


def _extract_wait_metric(row: Mapping[str, Any]) -> float | None:
    """Mengambil metrik waktu tunggu satu tiket bila tersedia dan terbatas."""
    for key in ("wait_minutes", "wait_time", "waiting_minutes"):
        val = row.get(key)
        if _is_finite_number(val):
            return float(val)
    return None


def _compute_numeric_delta(
    fifo_value: Any,
    priority_value: Any,
) -> float | None:
    """Menghitung selisih ``priority_value - fifo_value`` jika keduanya numerik."""
    if _is_finite_number(fifo_value) and _is_finite_number(priority_value):
        return round(float(priority_value) - float(fifo_value), 4)
    return None


def serialize_comparison(
    fifo_summary: Mapping[str, Any],
    priority_summary: Mapping[str, Any],
    *,
    scenario_name: str = "FIFO vs Priority Queue",
    input_tickets: Iterable[Mapping[str, Any] | Ticket] | None = None,
    notes: Iterable[str] | None = None,
    is_provisional: bool = False,
) -> dict[str, Any]:
    """Menyusun data perbandingan FIFO dan Priority Queue yang siap divisualisasikan.

    Menghasilkan metrik ringkas, selisih ``priority - fifo`` (negatif berarti
    lebih cepat pada Priority Queue), serta dataset grafik batang per tiket
    dan per tingkat prioritas.
    """
    if not isinstance(fifo_summary, Mapping):
        raise TypeError(
            "fifo_summary harus berupa Mapping, "
            f"bukan {type(fifo_summary).__name__}."
        )
    if not isinstance(priority_summary, Mapping):
        raise TypeError(
            "priority_summary harus berupa Mapping, "
            f"bukan {type(priority_summary).__name__}."
        )
    title = validate_non_empty_str(scenario_name, "scenario_name")
    validate_bool(is_provisional, "is_provisional")

    fifo_rows = _extract_ticket_rows(fifo_summary)
    prio_rows = _extract_ticket_rows(priority_summary)

    def _row_identity(row: Mapping[str, Any]) -> Any:
        if "ticket_id" in row and row["ticket_id"] is not None:
            raw = row["ticket_id"]
        else:
            raw = row.get("ticket_number")
        return (isinstance(raw, str), raw) if raw is not None else None

    fifo_by_id: dict[Any, Mapping[str, Any]] = {}
    for row in fifo_rows:
        ident = _row_identity(row)
        if ident is not None:
            fifo_by_id[ident] = row

    prio_by_id: dict[Any, Mapping[str, Any]] = {}
    for row in prio_rows:
        ident = _row_identity(row)
        if ident is not None:
            prio_by_id[ident] = row

    bar_by_ticket: list[dict[str, Any]] = []
    seen_keys: list[Any] = list(fifo_by_id)
    for key in prio_by_id:
        if key not in fifo_by_id:
            seen_keys.append(key)

    for key in seen_keys:
        f_row = fifo_by_id.get(key)
        p_row = prio_by_id.get(key)
        base = f_row or p_row or {}
        f_wait = _extract_wait_metric(f_row) if f_row is not None else None
        p_wait = _extract_wait_metric(p_row) if p_row is not None else None
        bar_by_ticket.append(
            {
                "ticket_id": _make_json_safe(base.get("ticket_id")),
                "ticket_number": _make_json_safe(base.get("ticket_number")),
                "initial_priority": _make_json_safe(
                    base.get("initial_priority") or base.get("priority")
                ),
                "fifo_wait_minutes": f_wait,
                "priority_wait_minutes": p_wait,
                "delta_minutes": _compute_numeric_delta(f_wait, p_wait),
            }
        )

    fifo_by_prio = fifo_summary.get("average_wait_by_priority")
    prio_by_prio = priority_summary.get("average_wait_by_priority")
    if not isinstance(fifo_by_prio, Mapping):
        fifo_by_prio = {}
    if not isinstance(prio_by_prio, Mapping):
        prio_by_prio = {}

    bar_by_priority: list[dict[str, Any]] = []
    for level in PRIORITY_EXECUTION_ORDER:
        f_val = fifo_by_prio.get(level.value)
        p_val = prio_by_prio.get(level.value)
        bar_by_priority.append(
            {
                "priority": level.value,
                "fifo_avg_wait_minutes": float(f_val) if _is_finite_number(f_val) else None,
                "priority_avg_wait_minutes": float(p_val) if _is_finite_number(p_val) else None,
                "delta_minutes": _compute_numeric_delta(f_val, p_val),
            }
        )
    bar_by_priority.append(
        {
            "priority": "OVERALL",
            "fifo_avg_wait_minutes": (
                float(fifo_summary["average_wait_minutes"])
                if _is_finite_number(fifo_summary.get("average_wait_minutes"))
                else None
            ),
            "priority_avg_wait_minutes": (
                float(priority_summary["average_wait_minutes"])
                if _is_finite_number(priority_summary.get("average_wait_minutes"))
                else None
            ),
            "delta_minutes": _compute_numeric_delta(
                fifo_summary.get("average_wait_minutes"),
                priority_summary.get("average_wait_minutes"),
            ),
        }
    )

    serialized_inputs: list[Any] = []
    if input_tickets is not None:
        if isinstance(input_tickets, (str, bytes)):
            raise ValueError("input_tickets tidak boleh berupa string atau bytes.")
        for item in input_tickets:
            serialized_inputs.append(_make_json_safe(item, include_internal=True))

    serialized_notes: list[str] = []
    if notes is not None:
        if isinstance(notes, (str, bytes)):
            raise ValueError("notes tidak boleh berupa string atau bytes.")
        serialized_notes = [validate_non_empty_str(n, "note") for n in notes]

    return {
        "scenario_name": title,
        "is_provisional": is_provisional,
        "input_tickets": serialized_inputs,
        "fifo": _make_json_safe(fifo_summary),
        "priority_queue": _make_json_safe(priority_summary),
        "summary_metrics": {
            "average_wait_delta_minutes": _compute_numeric_delta(
                fifo_summary.get("average_wait_minutes"),
                priority_summary.get("average_wait_minutes"),
            ),
            "max_wait_delta_minutes": _compute_numeric_delta(
                fifo_summary.get("max_wait_minutes"),
                priority_summary.get("max_wait_minutes"),
            ),
            "fifo_promotions_count": _make_json_safe(
                fifo_summary.get("promotions_count", 0)
            ),
            "priority_promotions_count": _make_json_safe(
                priority_summary.get("promotions_count", 0)
            ),
        },
        "charts": {
            "bar_chart_wait_by_ticket": bar_by_ticket,
            "bar_chart_avg_by_priority": bar_by_priority,
        },
        "notes": serialized_notes,
    }


def to_json(
    payload: Any,
    *,
    indent: int | None = 2,
    ensure_ascii: bool = False,
) -> str:
    """Mengonversi payload visualisasi ke string JSON valid (tanpa ``NaN``/``Inf``)."""
    validate_bool(ensure_ascii, "ensure_ascii")
    return json.dumps(
        _make_json_safe(payload),
        indent=indent,
        ensure_ascii=ensure_ascii,
        allow_nan=False,
    )


__all__ = [
    "capture_operation_diff",
    "serialize_admin_queue_view",
    "serialize_aging_events",
    "serialize_aging_state",
    "serialize_binary_heap",
    "serialize_comparison",
    "serialize_dispatch_proposals",
    "serialize_linked_queue",
    "serialize_priority_queue",
    "to_json",
]