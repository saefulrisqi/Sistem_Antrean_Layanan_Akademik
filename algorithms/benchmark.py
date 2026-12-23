"""Suite benchmark kinerja dan penskalaan algoritma QDEMIC.

Mengukur waktu eksekusi, puncak alokasi memori opsional, dan rasio penskalaan
seluruh struktur data internal (``LinkedQueue``, ``BinaryMinHeap``,
``PriorityQueue``, ``AgingManager``, ``MovingAverageTracker``,
``WaitTimeEstimator``, ``OfficerAssigner``) serta membandingkan performa dan
waktu tunggu simulasi FIFO vs Priority Queue pada beban kerja sintetis yang
deterministik. Seluruh modul memakai Python Standard Library saja.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import math
import platform
import random
import sys
import time
import tracemalloc
from typing import Any, Final

from algorithms.aging import AgingManager, DEFAULT_AGING_THRESHOLD_MINUTES
from algorithms.binary_heap import BinaryMinHeap
from algorithms.enums import Priority, TicketStatus
from algorithms.linked_queue import LinkedQueue
from algorithms.models import (
    AIAgent,
    EMPTY,
    Officer,
    ServiceConfig,
    Ticket,
    WIB,
    ensure_aware_datetime,
    format_iso_datetime,
    validate_bool,
    validate_int,
    validate_non_empty_str,
    validate_positive_number,
)
from algorithms.moving_average import DEFAULT_WINDOW_SIZE, MovingAverageTracker
from algorithms.multi_server_scheduler import (
    MultiServerScheduler,
    create_default_agents,
)
from algorithms.officer_assignment import OfficerAssigner
from algorithms.operating_calendar import OperatingCalendar
from algorithms.priority_queue import PriorityQueue
from algorithms.simulation import (
    SimulationTicketSpec,
    create_default_calendar,
    run_fifo_simulation,
    run_priority_simulation,
)
from algorithms.wait_time_estimator import WaitTimeEstimator

DEFAULT_SEED: Final[int] = 2026
DEFAULT_WARMUP_ROUNDS: Final[int] = 1
DEFAULT_REPEAT_ROUNDS: Final[int] = 3
DEFAULT_QUEUE_SIZES: Final[tuple[int, ...]] = (100, 1_000, 10_000)
DEFAULT_ESTIMATOR_SIZES: Final[tuple[int, ...]] = (50, 200, 500)
DEFAULT_OFFICER_COUNTS: Final[tuple[int, ...]] = (10, 100, 1_000)
DEFAULT_SIMULATION_SIZES: Final[tuple[int, ...]] = (100, 250, 500)
DEFAULT_PRIORITY_WEIGHTS: Final[tuple[tuple[Priority, float], ...]] = (
    (Priority.HIGH, 0.2),
    (Priority.MEDIUM, 0.3),
    (Priority.LOW, 0.5),
)

_PRIORITY_SERVICE_MAP: Final[dict[Priority, tuple[int, int, str, float]]] = {
    Priority.HIGH: (11, 1, "Administrasi Mendesak", 6.0),
    Priority.MEDIUM: (21, 2, "Perubahan Akademik", 8.0),
    Priority.LOW: (31, 3, "Informasi Umum", 10.0),
}
_PRIORITY_PREFIX_MAP: Final[dict[Priority, str]] = {
    Priority.HIGH: "A",
    Priority.MEDIUM: "B",
    Priority.LOW: "C",
}
_EXPECTED_COMPLEXITY: Final[dict[str, str]] = {
    "pq_insert": "O(log n) per op",
    "pq_search": "O(1) per op",
    "pq_update_priority": "O(log n) per op",
    "pq_remove": "O(log n) per op",
    "pq_extract_min": "O(log n) per op",
    "lq_enqueue": "O(1) per op",
    "lq_dequeue": "O(1) per op",
    "bh_insert": "O(log n) per op",
    "bh_extract_min": "O(log n) per op",
    "aging_refresh": "O(n + k log n) per panggilan",
    "ma_record_duration": "O(1) per op",
    "ma_get_average": "O(1) per op",
    "estimator_estimate_all": "O((n + a)(a + log(n + a + 1)))",
    "officer_select": "O(h) per op",
}


def _validate_seed(seed: int) -> int:
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError(f"Nilai seed harus berupa integer, bukan {type(seed).__name__}.")
    return seed


def _validate_positive_int_sequence(
    values: Iterable[int],
    field_name: str,
) -> tuple[int, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{field_name} tidak boleh berupa string atau bytes.")
    items = tuple(validate_int(v, field_name, min_value=1) for v in values)
    if not items:
        raise ValueError(f"{field_name} tidak boleh kosong.")
    return items


def _validate_ratio(value: int | float, field_name: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
    ):
        raise ValueError(f"{field_name} harus berupa angka terbatas.")
    ratio = float(value)
    if not (0.0 <= ratio <= 1.0):
        raise ValueError(f"{field_name} harus berada pada rentang 0.0 hingga 1.0.")
    return ratio


def _validate_priority_weights(
    weights: Mapping[Priority | str, int | float]
    | Sequence[tuple[Priority | str, int | float]]
    | None,
) -> tuple[list[Priority], list[float]]:
    pairs: Iterable[tuple[Priority | str, int | float]]
    if weights is None:
        pairs = DEFAULT_PRIORITY_WEIGHTS
    elif isinstance(weights, Mapping):
        pairs = weights.items()
    elif isinstance(weights, (str, bytes)):
        raise ValueError("priority_weights tidak boleh berupa string atau bytes.")
    else:
        pairs = weights

    priorities: list[Priority] = []
    values: list[float] = []
    for raw_prio, raw_weight in pairs:
        priorities.append(Priority.from_value(raw_prio))
        values.append(float(validate_positive_number(raw_weight, "priority_weight")))
    if not priorities:
        raise ValueError("priority_weights tidak boleh kosong.")
    return priorities, values


def _default_service_configs() -> list[ServiceConfig]:
    return [
        ServiceConfig(sid, cid, name, prio.value, spm)
        for prio, (sid, cid, name, spm) in _PRIORITY_SERVICE_MAP.items()
    ]


@dataclass(frozen=True)
class BenchmarkTiming:
    """Hasil pengukuran satu operasi benchmark pada ukuran beban tertentu."""

    operation: str
    size: int
    ops_per_round: int
    repeats: int
    total_ms: float
    avg_ms: float
    avg_us_per_op: float
    min_ms: float
    max_ms: float
    ops_per_second: float | None
    peak_memory_bytes: int | None = None
    expected_complexity: str | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi hasil pengukuran ke dictionary JSON-serializable."""
        return {
            "operation": self.operation,
            "size": self.size,
            "ops_per_round": self.ops_per_round,
            "repeats": self.repeats,
            "total_ms": round(self.total_ms, 4),
            "avg_ms": round(self.avg_ms, 4),
            "avg_us_per_op": round(self.avg_us_per_op, 4),
            "min_ms": round(self.min_ms, 4),
            "max_ms": round(self.max_ms, 4),
            "ops_per_second": (
                None if self.ops_per_second is None else round(self.ops_per_second, 2)
            ),
            "peak_memory_bytes": self.peak_memory_bytes,
            "expected_complexity": self.expected_complexity,
            "metadata": {} if self.metadata is None else dict(self.metadata),
        }


@dataclass(frozen=True)
class BenchmarkReport:
    """Laporan lengkap eksekusi suite benchmark QDEMIC."""

    generated_at: datetime
    seed: int
    python_version: str
    platform_info: str
    timings: tuple[BenchmarkTiming, ...]
    simulation_comparisons: tuple[dict[str, Any], ...]
    scaling_checks: tuple[dict[str, Any], ...]
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Mengonversi seluruh laporan benchmark ke dict JSON-serializable."""
        return {
            "generated_at": format_iso_datetime(self.generated_at, to_wib=True),
            "seed": self.seed,
            "python_version": self.python_version,
            "platform": self.platform_info,
            "metadata": dict(self.metadata),
            "timings": [item.to_dict() for item in self.timings],
            "scaling_checks": [dict(item) for item in self.scaling_checks],
            "simulation_comparisons": [
                dict(item) for item in self.simulation_comparisons
            ],
        }

    def to_json(self, *, indent: int | None = 2, ensure_ascii: bool = False) -> str:
        """Menserialisasi laporan benchmark ke string JSON valid."""
        validate_bool(ensure_ascii, "ensure_ascii")
        return json.dumps(
            self.to_dict(),
            indent=indent,
            ensure_ascii=ensure_ascii,
            allow_nan=False,
        )

    def to_markdown(self) -> str:
        """Memformat laporan benchmark menjadi tabel Markdown siap dokumentasi."""
        return format_benchmark_markdown(self)


def _measure_operation(
    *,
    operation: str,
    size: int,
    ops_per_round: int,
    setup_fn: Callable[[], Any],
    run_fn: Callable[[Any], Any],
    verify_fn: Callable[[Any, Any], None] | None = None,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    measure_memory: bool = False,
    metadata: dict[str, Any] | None = None,
) -> BenchmarkTiming:
    """Mengukur waktu eksekusi murni ``run_fn`` terpisah dari tahap ``setup_fn``."""
    op_name = validate_non_empty_str(operation, "operation")
    validated_size = validate_int(size, "size", min_value=1)
    validated_ops = validate_int(ops_per_round, "ops_per_round", min_value=1)
    validated_repeats = validate_int(repeats, "repeats", min_value=1)
    validated_warmup = validate_int(warmup, "warmup", min_value=0)
    validate_bool(measure_memory, "measure_memory")

    for _ in range(validated_warmup):
        state = setup_fn()
        output = run_fn(state)
        if verify_fn is not None:
            verify_fn(state, output)

    round_ns: list[int] = []
    for _ in range(validated_repeats):
        state = setup_fn()
        t0 = time.perf_counter_ns()
        output = run_fn(state)
        elapsed_ns = time.perf_counter_ns() - t0
        round_ns.append(elapsed_ns)
        if verify_fn is not None:
            verify_fn(state, output)

    peak_bytes: int | None = None
    if measure_memory:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            state = setup_fn()
            tracemalloc.reset_peak()
            output = run_fn(state)
            _, peak_bytes = tracemalloc.get_traced_memory()
            if verify_fn is not None:
                verify_fn(state, output)
        finally:
            if not was_tracing:
                tracemalloc.stop()

    total_ns = sum(round_ns)
    avg_ns = total_ns / validated_repeats
    avg_ms = avg_ns / 1_000_000.0
    total_ms = total_ns / 1_000_000.0
    min_ms = min(round_ns) / 1_000_000.0
    max_ms = max(round_ns) / 1_000_000.0
    avg_us_per_op = (avg_ns / 1_000.0) / validated_ops
    ops_per_sec = (
        (validated_ops / (avg_ns / 1_000_000_000.0)) if avg_ns > 0 else None
    )

    return BenchmarkTiming(
        operation=op_name,
        size=validated_size,
        ops_per_round=validated_ops,
        repeats=validated_repeats,
        total_ms=total_ms,
        avg_ms=avg_ms,
        avg_us_per_op=avg_us_per_op,
        min_ms=min_ms,
        max_ms=max_ms,
        ops_per_second=ops_per_sec,
        peak_memory_bytes=peak_bytes,
        expected_complexity=_EXPECTED_COMPLEXITY.get(op_name),
        metadata=metadata,
    )


def generate_synthetic_tickets(
    count: int,
    *,
    seed: int = DEFAULT_SEED,
    base_time: datetime | str | None = None,
    priority_weights: Mapping[Priority | str, int | float]
    | Sequence[tuple[Priority | str, int | float]]
    | None = None,
    start_id: int = 1,
    step_microseconds: int = 1,
) -> list[Ticket]:
    """Membangkitkan daftar ``Ticket`` sintetis ``WAITING`` yang deterministik."""
    total = validate_int(count, "count", min_value=1)
    rng = random.Random(_validate_seed(seed))
    first_id = validate_int(start_id, "start_id", min_value=1)
    step_us = validate_int(step_microseconds, "step_microseconds", min_value=1)
    start = (
        datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
        if base_time is None
        else ensure_aware_datetime(base_time, "base_time", to_wib=True)
    )
    priorities, weights = _validate_priority_weights(priority_weights)

    tickets: list[Ticket] = []
    for offset in range(total):
        tid = first_id + offset
        prio = rng.choices(priorities, weights=weights, k=1)[0]
        service_id, category_id, _, _ = _PRIORITY_SERVICE_MAP[prio]
        prefix = _PRIORITY_PREFIX_MAP[prio]
        entered_at = start + timedelta(microseconds=offset * step_us)
        tickets.append(
            Ticket(
                ticket_id=tid,
                ticket_number=f"{prefix}{tid:05d}",
                user_id=f"user-{(offset % 500) + 1}",
                category_id=category_id,
                service_id=service_id,
                description=f"Tiket benchmark #{tid} ({prio.value})",
                initial_priority=prio,
                current_priority=prio,
                status=TicketStatus.WAITING,
                created_at=entered_at,
                queue_entered_at=entered_at,
                aging_started_at=entered_at,
                program_code="IF" if offset % 2 == 0 else "SI",
            )
        )
    return tickets


def generate_simulation_specs(
    count: int,
    *,
    seed: int = DEFAULT_SEED,
    base_time: datetime | str | None = None,
    arrival_interval_minutes: int | float = 0.85,
    priority_weights: Mapping[Priority | str, int | float]
    | Sequence[tuple[Priority | str, int | float]]
    | None = None,
    min_duration_minutes: int | float = 2.0,
    max_duration_minutes: int | float = 12.0,
    escalate_ratio: int | float = 0.0,
    failure_ratio: int | float = 0.0,
    human_duration_minutes: int | float = 15.0,
) -> list[SimulationTicketSpec]:
    """Membangkitkan skenario ``SimulationTicketSpec`` deterministik."""
    total = validate_int(count, "count", min_value=1)
    rng = random.Random(_validate_seed(seed))
    interval = float(
        validate_positive_number(arrival_interval_minutes, "arrival_interval_minutes")
    )
    min_dur = float(
        validate_positive_number(min_duration_minutes, "min_duration_minutes")
    )
    max_dur = float(
        validate_positive_number(max_duration_minutes, "max_duration_minutes")
    )
    if max_dur < min_dur:
        raise ValueError("max_duration_minutes tidak boleh lebih kecil dari min_duration_minutes.")
    esc_ratio = _validate_ratio(escalate_ratio, "escalate_ratio")
    fail_ratio = _validate_ratio(failure_ratio, "failure_ratio")
    human_dur = float(
        validate_positive_number(human_duration_minutes, "human_duration_minutes")
    )
    start = (
        datetime(2026, 12, 21, 8, 0, tzinfo=WIB)
        if base_time is None
        else ensure_aware_datetime(base_time, "base_time", to_wib=True)
    )
    priorities, weights = _validate_priority_weights(priority_weights)

    specs: list[SimulationTicketSpec] = []
    for idx in range(1, total + 1):
        prio = rng.choices(priorities, weights=weights, k=1)[0]
        service_id, category_id, _, _ = _PRIORITY_SERVICE_MAP[prio]
        prefix = _PRIORITY_PREFIX_MAP[prio]
        arrival = start + timedelta(minutes=(idx - 1) * interval)
        duration = round(rng.uniform(min_dur, max_dur), 2)
        is_escalate = rng.random() < esc_ratio
        is_failure = rng.random() < fail_ratio
        specs.append(
            SimulationTicketSpec(
                ticket_id=idx,
                ticket_number=f"{prefix}{idx:05d}",
                priority=prio,
                arrival_time=arrival,
                service_duration_minutes=max(0.5, duration),
                service_id=service_id,
                category_id=category_id,
                user_id=f"sim-user-{(idx % 500) + 1}",
                description=f"Tiket simulasi benchmark #{idx}",
                program_code="IF" if idx % 2 == 0 else "SI",
                outcome="ESCALATE" if is_escalate else "AI",
                human_duration_minutes=human_dur if is_escalate else None,
                is_failure=is_failure,
            )
        )
    return specs


def generate_officers(
    count: int,
    *,
    program_codes: Sequence[str] = ("IF", "SI"),
    seed: int = DEFAULT_SEED,
    max_initial_load: int = 10,
) -> list[Officer]:
    """Membangkitkan daftar petugas akademik manusia dengan beban awal acak stabil."""
    total = validate_int(count, "count", min_value=1)
    rng = random.Random(_validate_seed(seed))
    max_load = validate_int(max_initial_load, "max_initial_load", min_value=0)
    if isinstance(program_codes, (str, bytes)) or not program_codes:
        raise ValueError("program_codes harus berupa sequence non-kosong.")
    codes = [validate_non_empty_str(code, "program_code") for code in program_codes]

    return [
        Officer(
            uid,
            codes[(uid - 1) % len(codes)],
            f"Petugas {uid}",
            True,
            rng.randint(0, max_load),
        )
        for uid in range(1, total + 1)
    ]


def benchmark_priority_queue_ops(
    sizes: Iterable[int] = DEFAULT_QUEUE_SIZES,
    *,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur seluruh operasi utama ``PriorityQueue`` tiga-heap."""
    validated_sizes = _validate_positive_int_sequence(sizes, "sizes")
    validated_seed = _validate_seed(seed)
    base_time = datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
    results: list[BenchmarkTiming] = []

    for size in validated_sizes:
        tickets = generate_synthetic_tickets(
            size,
            seed=validated_seed,
            base_time=base_time,
        )
        rng = random.Random(validated_seed + size)
        lookup_ids = [t.ticket_id for t in tickets]
        rng.shuffle(lookup_ids)
        update_plan = [
            (
                t.ticket_id,
                t.current_priority.promoted
                if t.current_priority.can_promote
                else Priority.MEDIUM,
            )
            for t in tickets
        ]
        rng.shuffle(update_plan)
        remove_ids = list(lookup_ids)
        update_time = base_time + timedelta(microseconds=size + 1_000_000)

        def _build_queue(items: list[Ticket] = tickets) -> PriorityQueue:
            pq = PriorityQueue()
            for ticket in items:
                pq.insert(ticket)
            return pq

        # Insert
        results.append(
            _measure_operation(
                operation="pq_insert",
                size=size,
                ops_per_round=size,
                setup_fn=lambda: PriorityQueue(),
                run_fn=lambda pq, items=tickets: [pq.insert(t) for t in items],
                verify_fn=lambda pq, _, expected=size: _require_equal(
                    pq.size(), expected, "pq_insert size"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

        # Search by ticket_id
        results.append(
            _measure_operation(
                operation="pq_search",
                size=size,
                ops_per_round=size,
                setup_fn=_build_queue,
                run_fn=lambda pq, ids=lookup_ids: sum(
                    1 for tid in ids if pq.search_ticket(tid) is not None
                ),
                verify_fn=lambda _, found, expected=size: _require_equal(
                    found, expected, "pq_search found"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

        # Update priority
        results.append(
            _measure_operation(
                operation="pq_update_priority",
                size=size,
                ops_per_round=size,
                setup_fn=_build_queue,
                run_fn=lambda pq, plan=update_plan, ut=update_time: [
                    pq.update_priority(
                        tid,
                        target,
                        entered_at=ut,
                        reset_aging=True,
                        aging_started_at=ut,
                    )
                    for tid, target in plan
                ],
                verify_fn=lambda pq, _, expected=size: _require_equal(
                    pq.size(), expected, "pq_update_priority size"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

        # Remove by ticket_id (urutan acak)
        results.append(
            _measure_operation(
                operation="pq_remove",
                size=size,
                ops_per_round=size,
                setup_fn=_build_queue,
                run_fn=lambda pq, ids=remove_ids: sum(
                    1 for tid in ids if pq.remove(tid) is not EMPTY
                ),
                verify_fn=lambda pq, removed, expected=size: _require_equal(
                    removed, expected, "pq_remove count"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

        # Extract min
        def _drain_pq(pq: PriorityQueue) -> int:
            count = 0
            while pq.extract_min() is not EMPTY:
                count += 1
            return count

        results.append(
            _measure_operation(
                operation="pq_extract_min",
                size=size,
                ops_per_round=size,
                setup_fn=_build_queue,
                run_fn=_drain_pq,
                verify_fn=lambda pq, extracted, expected=size: _require_equal(
                    extracted, expected, "pq_extract_min count"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

    return results


def benchmark_linked_queue_ops(
    sizes: Iterable[int] = DEFAULT_QUEUE_SIZES,
    *,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur operasi ``enqueue`` dan ``dequeue`` pada ``LinkedQueue`` (FIFO)."""
    validated_sizes = _validate_positive_int_sequence(sizes, "sizes")
    validated_seed = _validate_seed(seed)
    results: list[BenchmarkTiming] = []

    for size in validated_sizes:
        tickets = generate_synthetic_tickets(size, seed=validated_seed)

        def _build_lq(items: list[Ticket] = tickets) -> LinkedQueue[Ticket]:
            lq: LinkedQueue[Ticket] = LinkedQueue()
            for ticket in items:
                lq.enqueue(ticket)
            return lq

        def _drain_lq(lq: LinkedQueue[Ticket]) -> int:
            count = 0
            while lq.dequeue() is not EMPTY:
                count += 1
            return count

        results.append(
            _measure_operation(
                operation="lq_enqueue",
                size=size,
                ops_per_round=size,
                setup_fn=lambda: LinkedQueue(),
                run_fn=lambda lq, items=tickets: [lq.enqueue(t) for t in items],
                verify_fn=lambda lq, _: _require_true(
                    not lq.is_empty(), "lq_enqueue non-empty"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )
        results.append(
            _measure_operation(
                operation="lq_dequeue",
                size=size,
                ops_per_round=size,
                setup_fn=_build_lq,
                run_fn=_drain_lq,
                verify_fn=lambda _, dequeued, expected=size: _require_equal(
                    dequeued, expected, "lq_dequeue count"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

    return results


def benchmark_binary_heap_ops(
    sizes: Iterable[int] = DEFAULT_QUEUE_SIZES,
    *,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur operasi ``insert`` dan ``extract_min`` pada ``BinaryMinHeap``."""
    validated_sizes = _validate_positive_int_sequence(sizes, "sizes")
    validated_seed = _validate_seed(seed)
    results: list[BenchmarkTiming] = []

    for size in validated_sizes:
        rng = random.Random(validated_seed + size)
        items = [(idx, rng.randint(1, size * 10)) for idx in range(1, size + 1)]
        key_fn = lambda pair: (pair[1], pair[0])
        id_fn = lambda pair: pair[0]

        def _build_heap(
            data: list[tuple[int, int]] = items,
        ) -> BinaryMinHeap[tuple[int, int]]:
            heap: BinaryMinHeap[tuple[int, int]] = BinaryMinHeap(
                key_func=key_fn,
                id_func=id_fn,
            )
            for item in data:
                heap.insert(item)
            return heap

        def _drain_heap(heap: BinaryMinHeap[tuple[int, int]]) -> int:
            count = 0
            while heap.extract_min() is not EMPTY:
                count += 1
            return count

        results.append(
            _measure_operation(
                operation="bh_insert",
                size=size,
                ops_per_round=size,
                setup_fn=lambda: BinaryMinHeap(key_func=key_fn, id_func=id_fn),
                run_fn=lambda heap, data=items: [heap.insert(pair) for pair in data],
                verify_fn=lambda heap, _: _require_true(
                    not heap.is_empty(), "bh_insert non-empty"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )
        results.append(
            _measure_operation(
                operation="bh_extract_min",
                size=size,
                ops_per_round=size,
                setup_fn=_build_heap,
                run_fn=_drain_heap,
                verify_fn=lambda _, extracted, expected=size: _require_equal(
                    extracted, expected, "bh_extract_min count"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
            )
        )

    return results


def benchmark_aging_refresh(
    sizes: Iterable[int] = DEFAULT_QUEUE_SIZES,
    *,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    threshold_minutes: int | float = DEFAULT_AGING_THRESHOLD_MINUTES,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur ``AgingManager.refresh()`` dengan separuh tiket jatuh tempo."""
    validated_sizes = _validate_positive_int_sequence(sizes, "sizes")
    validated_seed = _validate_seed(seed)
    threshold = validate_positive_number(threshold_minutes, "threshold_minutes")
    calendar = create_default_calendar()
    mon_0900 = datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
    mon_1030 = datetime(2026, 12, 21, 10, 30, tzinfo=WIB)
    eval_time = mon_0900 + timedelta(minutes=float(threshold) + 1.0)
    results: list[BenchmarkTiming] = []

    for size in validated_sizes:
        due_count = size // 2
        fresh_count = size - due_count
        due_tickets = generate_synthetic_tickets(
            due_count if due_count > 0 else 1,
            seed=validated_seed,
            base_time=mon_0900,
            start_id=1,
        )[:due_count]
        fresh_tickets = generate_synthetic_tickets(
            fresh_count,
            seed=validated_seed + 1,
            base_time=mon_1030,
            start_id=due_count + 1,
        )
        all_tickets = due_tickets + fresh_tickets
        expected_promotions = sum(
            1 for ticket in due_tickets if ticket.current_priority.can_promote
        )

        def _setup(
            items: list[Ticket] = all_tickets,
        ) -> tuple[PriorityQueue, AgingManager]:
            pq = PriorityQueue()
            for ticket in items:
                pq.insert(ticket)
            return pq, AgingManager(calendar, threshold_minutes=threshold)

        def _verify(
            state: tuple[PriorityQueue, AgingManager],
            events: list[Any],
            expected: int = expected_promotions,
        ) -> None:
            pq, manager = state
            _require_equal(len(events), expected, "aging_refresh promotions")
            second_pass = manager.refresh(pq, eval_time, record_history=False)
            _require_equal(len(second_pass), 0, "aging_refresh idempotency")

        results.append(
            _measure_operation(
                operation="aging_refresh",
                size=size,
                ops_per_round=size,
                setup_fn=_setup,
                run_fn=lambda state, now=eval_time: state[1].refresh(
                    state[0], now, record_history=False
                ),
                verify_fn=_verify,
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
                metadata={
                    "threshold_minutes": threshold,
                    "expected_promotions": expected_promotions,
                },
            )
        )

    return results


def benchmark_moving_average(
    ops_count: int = 10_000,
    *,
    num_services: int = 10,
    window_size: int = DEFAULT_WINDOW_SIZE,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur ``record_duration`` dan ``get_average`` pada circular buffer."""
    total_ops = validate_int(ops_count, "ops_count", min_value=1)
    services = validate_int(num_services, "num_services", min_value=1)
    window = validate_int(window_size, "window_size", min_value=1)
    rng = random.Random(_validate_seed(seed))

    service_ids = list(range(1, services + 1))
    samples = [
        (service_ids[idx % services], round(rng.uniform(2.0, 20.0), 2))
        for idx in range(total_ops)
    ]

    def _setup_populated() -> MovingAverageTracker:
        tracker = MovingAverageTracker(window_size=window)
        for sid in service_ids:
            tracker.register_service(sid, 10.0)
        for sid, duration in samples[: min(len(samples), services * window)]:
            tracker.record_duration(sid, duration)
        return tracker

    record_timing = _measure_operation(
        operation="ma_record_duration",
        size=total_ops,
        ops_per_round=total_ops,
        setup_fn=lambda: MovingAverageTracker(window_size=window),
        run_fn=lambda tr: [tr.record_duration(sid, dur) for sid, dur in samples],
        verify_fn=lambda tr, _: _require_true(
            tr.validate_invariants(), "ma_record_duration invariants"
        ),
        repeats=repeats,
        warmup=warmup,
        measure_memory=measure_memory,
        metadata={"num_services": services, "window_size": window},
    )
    avg_timing = _measure_operation(
        operation="ma_get_average",
        size=total_ops,
        ops_per_round=total_ops,
        setup_fn=_setup_populated,
        run_fn=lambda tr: sum(
            tr.get_average(sid) or 0.0 for sid, _ in samples
        ),
        verify_fn=lambda _, total: _require_true(total > 0.0, "ma_get_average sum"),
        repeats=repeats,
        warmup=warmup,
        measure_memory=measure_memory,
        metadata={"num_services": services, "window_size": window},
    )
    return [record_timing, avg_timing]


def benchmark_wait_time_estimator(
    queue_sizes: Iterable[int] = DEFAULT_ESTIMATOR_SIZES,
    *,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur ``WaitTimeEstimator.estimate_all()`` pada tujuh agen AI awal."""
    validated_sizes = _validate_positive_int_sequence(queue_sizes, "queue_sizes")
    validated_seed = _validate_seed(seed)
    calendar = create_default_calendar()
    now = datetime(2026, 12, 21, 9, 30, tzinfo=WIB)
    base_time = datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
    results: list[BenchmarkTiming] = []

    for size in validated_sizes:
        tickets = generate_synthetic_tickets(
            size,
            seed=validated_seed,
            base_time=base_time,
        )

        def _setup(
            items: list[Ticket] = tickets,
        ) -> tuple[PriorityQueue, WaitTimeEstimator]:
            pq = PriorityQueue()
            for ticket in items:
                pq.insert(ticket)
            aging_mgr = AgingManager(calendar)
            scheduler = MultiServerScheduler(
                calendar,
                aging_mgr,
                agents=create_default_agents(),
            )
            tracker = MovingAverageTracker(service_configs=_default_service_configs())
            return pq, WaitTimeEstimator(scheduler, tracker)

        results.append(
            _measure_operation(
                operation="estimator_estimate_all",
                size=size,
                ops_per_round=size,
                setup_fn=_setup,
                run_fn=lambda state, ts=now: state[1].estimate_all(state[0], ts),
                verify_fn=lambda _, estimates, expected=size: _require_equal(
                    len(estimates), expected, "estimator_estimate_all count"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
                metadata={"agents": 7},
            )
        )

    return results


def benchmark_officer_selection(
    officer_counts: Iterable[int] = DEFAULT_OFFICER_COUNTS,
    *,
    queries: int = 1_000,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> list[BenchmarkTiming]:
    """Mengukur kompleksitas $O(h)$ pemilihan petugas akademik manusia."""
    validated_counts = _validate_positive_int_sequence(officer_counts, "officer_counts")
    num_queries = validate_int(queries, "queries", min_value=1)
    validated_seed = _validate_seed(seed)
    t09 = datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
    ticket_if = Ticket(
        ticket_id=1,
        ticket_number="A00001",
        user_id="u1",
        category_id=1,
        service_id=11,
        description="Tiket uji pemilihan petugas",
        initial_priority=Priority.HIGH,
        current_priority=Priority.HIGH,
        status=TicketStatus.ESCALATED,
        created_at=t09,
        program_code="IF",
    )
    ticket_si = Ticket(
        ticket_id=2,
        ticket_number="A00002",
        user_id="u2",
        category_id=1,
        service_id=11,
        description="Tiket uji pemilihan petugas",
        initial_priority=Priority.HIGH,
        current_priority=Priority.HIGH,
        status=TicketStatus.ESCALATED,
        created_at=t09,
        program_code="SI",
    )
    query_tickets = [
        ticket_if if idx % 2 == 0 else ticket_si for idx in range(num_queries)
    ]
    results: list[BenchmarkTiming] = []

    for count in validated_counts:
        officers = generate_officers(count, seed=validated_seed)

        results.append(
            _measure_operation(
                operation="officer_select",
                size=count,
                ops_per_round=num_queries,
                setup_fn=lambda data=officers: OfficerAssigner(data),
                run_fn=lambda assigner, qlist=query_tickets: sum(
                    1 for ticket in qlist if assigner.select_officer(ticket) is not None
                ),
                verify_fn=lambda _, found, expected=num_queries: _require_equal(
                    found, expected, "officer_select found"
                ),
                repeats=repeats,
                warmup=warmup,
                measure_memory=measure_memory,
                metadata={"queries": num_queries},
            )
        )

    return results


def benchmark_simulation_comparison(
    sizes: Iterable[int] = DEFAULT_SIMULATION_SIZES,
    *,
    seed: int = DEFAULT_SEED,
    calendar: OperatingCalendar | None = None,
    agents: Iterable[AIAgent] | None = None,
    max_concurrency: int | None = None,
    arrival_interval_minutes: int | float = 0.85,
    aging_threshold_minutes: int | float = DEFAULT_AGING_THRESHOLD_MINUTES,
    enable_aging: bool = True,
    allow_cross_priority_help: bool = True,
) -> list[dict[str, Any]]:
    """Membandingkan performa waktu dan metrik antrean FIFO vs Priority Queue."""
    validated_sizes = _validate_positive_int_sequence(sizes, "sizes")
    validated_seed = _validate_seed(seed)
    resolved_calendar = create_default_calendar() if calendar is None else calendar
    if not isinstance(resolved_calendar, OperatingCalendar):
        raise TypeError(
            "calendar harus berupa OperatingCalendar atau None, "
            f"bukan {type(resolved_calendar).__name__}."
        )
    resolved_agents = create_default_agents() if agents is None else [a.copy() for a in agents]
    comparisons: list[dict[str, Any]] = []

    for size in validated_sizes:
        specs = generate_simulation_specs(
            size,
            seed=validated_seed + size,
            arrival_interval_minutes=arrival_interval_minutes,
        )

        t0 = time.perf_counter_ns()
        fifo_res = run_fifo_simulation(
            specs,
            calendar=resolved_calendar,
            agents=resolved_agents,
            max_concurrency=max_concurrency,
            scenario_name=f"Benchmark FIFO n={size}",
            record_trace=False,
        )
        fifo_ms = (time.perf_counter_ns() - t0) / 1_000_000.0

        t1 = time.perf_counter_ns()
        prio_res = run_priority_simulation(
            specs,
            calendar=resolved_calendar,
            agents=resolved_agents,
            max_concurrency=max_concurrency,
            enable_aging=enable_aging,
            aging_threshold_minutes=aging_threshold_minutes,
            allow_cross_priority_help=allow_cross_priority_help,
            service_configs=_default_service_configs(),
            scenario_name=f"Benchmark PQ n={size}",
            record_trace=False,
        )
        prio_ms = (time.perf_counter_ns() - t1) / 1_000_000.0

        def _delta(prio_val: float | None, fifo_val: float | None) -> float | None:
            if prio_val is None or fifo_val is None:
                return None
            return round(prio_val - fifo_val, 4)

        comparisons.append(
            {
                "size": size,
                "agents": len(resolved_agents),
                "arrival_interval_minutes": float(arrival_interval_minutes),
                "fifo_elapsed_ms": round(fifo_ms, 4),
                "priority_elapsed_ms": round(prio_ms, 4),
                "fifo_avg_wait_minutes": fifo_res.average_wait_minutes,
                "priority_avg_wait_minutes": prio_res.average_wait_minutes,
                "overall_avg_wait_delta_minutes": _delta(
                    prio_res.average_wait_minutes, fifo_res.average_wait_minutes
                ),
                "fifo_avg_wait_by_priority": dict(fifo_res.average_wait_by_priority),
                "priority_avg_wait_by_priority": dict(
                    prio_res.average_wait_by_priority
                ),
                "high_priority_delta_minutes": _delta(
                    prio_res.average_wait_by_priority.get("HIGH"),
                    fifo_res.average_wait_by_priority.get("HIGH"),
                ),
                "medium_priority_delta_minutes": _delta(
                    prio_res.average_wait_by_priority.get("MEDIUM"),
                    fifo_res.average_wait_by_priority.get("MEDIUM"),
                ),
                "low_priority_delta_minutes": _delta(
                    prio_res.average_wait_by_priority.get("LOW"),
                    fifo_res.average_wait_by_priority.get("LOW"),
                ),
                "fifo_max_wait_minutes": fifo_res.max_wait_minutes,
                "priority_max_wait_minutes": prio_res.max_wait_minutes,
                "fifo_throughput_per_hour": fifo_res.throughput_per_hour,
                "priority_throughput_per_hour": prio_res.throughput_per_hour,
                "promotions_count": len(prio_res.promotions),
            }
        )

    return comparisons


def compute_scaling_checks(
    timings: Iterable[BenchmarkTiming],
) -> list[dict[str, Any]]:
    """Menghitung rasio penskalaan empiris antara beban terkecil dan terbesar."""
    grouped: dict[str, list[BenchmarkTiming]] = {}
    for timing in timings:
        grouped.setdefault(timing.operation, []).append(timing)

    checks: list[dict[str, Any]] = []
    for operation, items in grouped.items():
        if len(items) < 2:
            continue
        ordered = sorted(items, key=lambda t: t.size)
        first, last = ordered[0], ordered[-1]
        if first.size == last.size or first.avg_us_per_op <= 0:
            continue

        size_ratio = last.size / first.size
        per_op_ratio = last.avg_us_per_op / first.avg_us_per_op
        total_time_ratio = (
            last.avg_ms / first.avg_ms if first.avg_ms > 0 else None
        )
        log_ratio = (
            math.log2(last.size) / math.log2(first.size)
            if first.size > 1
            else None
        )
        checks.append(
            {
                "operation": operation,
                "min_size": first.size,
                "max_size": last.size,
                "size_ratio": round(size_ratio, 2),
                "min_size_us_per_op": round(first.avg_us_per_op, 4),
                "max_size_us_per_op": round(last.avg_us_per_op, 4),
                "observed_per_op_ratio": round(per_op_ratio, 4),
                "observed_total_time_ratio": (
                    None if total_time_ratio is None else round(total_time_ratio, 4)
                ),
                "log2_size_ratio": (
                    None if log_ratio is None else round(log_ratio, 4)
                ),
                "expected_complexity": _EXPECTED_COMPLEXITY.get(operation),
            }
        )
    return checks


def run_full_benchmark_suite(
    *,
    queue_sizes: Iterable[int] = DEFAULT_QUEUE_SIZES,
    estimator_sizes: Iterable[int] = DEFAULT_ESTIMATOR_SIZES,
    officer_counts: Iterable[int] = DEFAULT_OFFICER_COUNTS,
    simulation_sizes: Iterable[int] = DEFAULT_SIMULATION_SIZES,
    moving_average_ops: int = 10_000,
    officer_queries: int = 1_000,
    repeats: int = DEFAULT_REPEAT_ROUNDS,
    warmup: int = DEFAULT_WARMUP_ROUNDS,
    seed: int = DEFAULT_SEED,
    measure_memory: bool = False,
) -> BenchmarkReport:
    """Menjalankan seluruh suite benchmark QDEMIC dan menyusun ``BenchmarkReport``."""
    timings: list[BenchmarkTiming] = []
    timings.extend(
        benchmark_priority_queue_ops(
            queue_sizes,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )
    timings.extend(
        benchmark_linked_queue_ops(
            queue_sizes,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )
    timings.extend(
        benchmark_binary_heap_ops(
            queue_sizes,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )
    timings.extend(
        benchmark_aging_refresh(
            queue_sizes,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )
    timings.extend(
        benchmark_moving_average(
            moving_average_ops,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )
    timings.extend(
        benchmark_wait_time_estimator(
            estimator_sizes,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )
    timings.extend(
        benchmark_officer_selection(
            officer_counts,
            queries=officer_queries,
            repeats=repeats,
            warmup=warmup,
            seed=seed,
            measure_memory=measure_memory,
        )
    )

    sim_comparisons = benchmark_simulation_comparison(
        simulation_sizes,
        seed=seed,
    )
    scaling_checks = compute_scaling_checks(timings)

    return BenchmarkReport(
        generated_at=datetime.now(WIB),
        seed=_validate_seed(seed),
        python_version=platform.python_version(),
        platform_info=platform.platform(),
        timings=tuple(timings),
        simulation_comparisons=tuple(sim_comparisons),
        scaling_checks=tuple(scaling_checks),
        metadata={
            "repeats": repeats,
            "warmup": warmup,
            "measure_memory": measure_memory,
            "queue_sizes": list(queue_sizes),
            "estimator_sizes": list(estimator_sizes),
            "officer_counts": list(officer_counts),
            "simulation_sizes": list(simulation_sizes),
        },
    )


def format_benchmark_markdown(report: BenchmarkReport) -> str:
    """Mengubah ``BenchmarkReport`` menjadi teks Markdown berformat tabel."""
    if not isinstance(report, BenchmarkReport):
        raise TypeError(
            "report harus berupa instance BenchmarkReport, "
            f"bukan {type(report).__name__}."
        )

    lines: list[str] = [
        "# Laporan Benchmark Algoritma QDEMIC",
        "",
        f"* **Waktu:** {format_iso_datetime(report.generated_at, to_wib=True)}",
        f"* **Seed:** {report.seed}",
        f"* **Python:** {report.python_version}",
        f"* **Platform:** {report.platform_info}",
        "",
        "## 1. Kinerja Operasi Struktur Data dan Algoritma",
        "",
        "| Operasi | Ukuran | Ops/Putaran | Rata-rata (ms) | Per Op (µs) | Ops/detik | Puncak Memori (KB) | Kompleksitas |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for item in report.timings:
        ops_str = "-" if item.ops_per_second is None else f"{item.ops_per_second:,.2f}"
        mem_str = (
            "-"
            if item.peak_memory_bytes is None
            else f"{item.peak_memory_bytes / 1024.0:,.2f}"
        )
        comp_str = item.expected_complexity or "-"
        lines.append(
            f"| `{item.operation}` | {item.size:,} | {item.ops_per_round:,} | "
            f"{item.avg_ms:.4f} | {item.avg_us_per_op:.4f} | {ops_str} | "
            f"{mem_str} | {comp_str} |"
        )

    if report.scaling_checks:
        lines.extend(
            [
                "",
                "## 2. Rasio Penskalaan Empiris",
                "",
                "| Operasi | Rentang Ukuran | Rasio Ukuran | Rasio Waktu/Op | Rasio log2(n) | Kompleksitas |",
                "| --- | --- | ---: | ---: | ---: | --- |",
            ]
        )
        for chk in report.scaling_checks:
            log_str = (
                "-"
                if chk["log2_size_ratio"] is None
                else f"{chk['log2_size_ratio']:.2f}x"
            )
            lines.append(
                f"| `{chk['operation']}` | {chk['min_size']:,} → {chk['max_size']:,} | "
                f"{chk['size_ratio']:.1f}x | {chk['observed_per_op_ratio']:.2f}x | "
                f"{log_str} | {chk['expected_complexity'] or '-'} |"
            )

    if report.simulation_comparisons:
        lines.extend(
            [
                "",
                "## 3. Perbandingan Simulasi FIFO vs Priority Queue",
                "",
                "| Tiket | FIFO (ms) | PQ (ms) | Avg FIFO (m) | Avg PQ (m) | Delta HIGH (m) | Delta LOW (m) | Promosi Aging |",
                "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for sim in report.simulation_comparisons:
            lines.append(
                f"| {sim['size']:,} | {sim['fifo_elapsed_ms']:.2f} | "
                f"{sim['priority_elapsed_ms']:.2f} | "
                f"{_fmt_opt(sim['fifo_avg_wait_minutes'])} | "
                f"{_fmt_opt(sim['priority_avg_wait_minutes'])} | "
                f"{_fmt_opt(sim['high_priority_delta_minutes'])} | "
                f"{_fmt_opt(sim['low_priority_delta_minutes'])} | "
                f"{sim['promotions_count']} |"
            )

    return "\n".join(lines)


def _fmt_opt(value: Any) -> str:
    if value is None:
        return "-"
    return f"{value:.2f}"


def _require_equal(actual: Any, expected: Any, label: str) -> None:
    if actual != expected:
        raise RuntimeError(
            f"Verifikasi benchmark gagal ({label}): diharapkan {expected!r}, aktual {actual!r}."
        )


def _require_true(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"Verifikasi benchmark gagal ({label}): kondisi bernilai False.")


def _parse_int_list(raw: str) -> list[int]:
    values = [item.strip() for item in raw.split(",") if item.strip()]
    if not values:
        raise argparse.ArgumentTypeError("Daftar ukuran tidak boleh kosong.")
    parsed: list[int] = []
    for item in values:
        try:
            num = int(item)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(
                f"Nilai ukuran tidak valid: {item!r}."
            ) from exc
        if num < 1:
            raise argparse.ArgumentTypeError(
                f"Nilai ukuran harus >= 1, bukan {num}."
            )
        parsed.append(num)
    return parsed


def main(argv: Sequence[str] | None = None) -> int:
    """Entrypoint CLI untuk menjalankan benchmark QDEMIC."""
    parser = argparse.ArgumentParser(
        description="Menjalankan suite benchmark algoritma QDEMIC."
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Gunakan ukuran beban kecil untuk verifikasi cepat.",
    )
    parser.add_argument(
        "--sizes",
        type=_parse_int_list,
        default=None,
        help="Ukuran antrean dipisahkan koma (mis. 100,1000,5000).",
    )
    parser.add_argument(
        "--sim-sizes",
        type=_parse_int_list,
        default=None,
        help="Jumlah tiket simulasi dipisahkan koma (mis. 100,250).",
    )
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEAT_ROUNDS)
    parser.add_argument("--warmup", type=int, default=DEFAULT_WARMUP_ROUNDS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--memory",
        action="store_true",
        help="Ukur puncak alokasi memori dengan tracemalloc.",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Format keluaran laporan (default: markdown).",
    )

    args = parser.parse_args(argv)
    if args.quick:
        queue_sizes = args.sizes or [50, 200]
        estimator_sizes = [25, 100]
        officer_counts = [10, 100]
        sim_sizes = args.sim_sizes or [30, 80]
        ma_ops = 1_000
        officer_queries = 200
        repeats = min(args.repeats, 2)
    else:
        queue_sizes = args.sizes or list(DEFAULT_QUEUE_SIZES)
        estimator_sizes = list(DEFAULT_ESTIMATOR_SIZES)
        officer_counts = list(DEFAULT_OFFICER_COUNTS)
        sim_sizes = args.sim_sizes or list(DEFAULT_SIMULATION_SIZES)
        ma_ops = 10_000
        officer_queries = 1_000
        repeats = args.repeats

    report = run_full_benchmark_suite(
        queue_sizes=queue_sizes,
        estimator_sizes=estimator_sizes,
        officer_counts=officer_counts,
        simulation_sizes=sim_sizes,
        moving_average_ops=ma_ops,
        officer_queries=officer_queries,
        repeats=repeats,
        warmup=args.warmup,
        seed=args.seed,
        measure_memory=args.memory,
    )

    output = report.to_json() if args.format == "json" else report.to_markdown()
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "BenchmarkReport",
    "BenchmarkTiming",
    "DEFAULT_ESTIMATOR_SIZES",
    "DEFAULT_OFFICER_COUNTS",
    "DEFAULT_PRIORITY_WEIGHTS",
    "DEFAULT_QUEUE_SIZES",
    "DEFAULT_REPEAT_ROUNDS",
    "DEFAULT_SEED",
    "DEFAULT_SIMULATION_SIZES",
    "DEFAULT_WARMUP_ROUNDS",
    "benchmark_aging_refresh",
    "benchmark_binary_heap_ops",
    "benchmark_linked_queue_ops",
    "benchmark_moving_average",
    "benchmark_officer_selection",
    "benchmark_priority_queue_ops",
    "benchmark_simulation_comparison",
    "benchmark_wait_time_estimator",
    "compute_scaling_checks",
    "format_benchmark_markdown",
    "generate_officers",
    "generate_simulation_specs",
    "generate_synthetic_tickets",
    "main",
    "run_full_benchmark_suite",
]