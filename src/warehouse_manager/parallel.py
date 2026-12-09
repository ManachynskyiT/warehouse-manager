"""Lab 09: threads, processes, synchronization and caching."""

import threading
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import Executor, ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from warehouse_manager.analytics import (
    CatalogArrays,
    StockStatistics,
    catalog_statistics_numpy,
    read_journal,
    risk_scores_python,
)

T = TypeVar("T")
Row = tuple[float, float, float]


def split_into_chunks(items: Sequence[T], parts: int) -> list[Sequence[T]]:
    """Split a sequence into `parts` nearly equal contiguous chunks."""
    if parts <= 0:
        raise ValueError("parts must be positive")
    size, rest = divmod(len(items), parts)
    chunks: list[Sequence[T]] = []
    start = 0
    for number in range(parts):
        end = start + size + (1 if number < rest else 0)
        if end > start:
            chunks.append(items[start:end])
        start = end
    return chunks


def _risk_in_executor(
    executor_type: Callable[..., Executor], rows: Sequence[Row], workers: int
) -> list[float]:
    chunks = split_into_chunks(rows, workers * 4)  # several chunks per worker: load balancing
    with executor_type(max_workers=workers) as executor:
        results = executor.map(risk_scores_python, chunks)
        return [score for chunk in results for score in chunk]


def risk_scores_threads(rows: Sequence[Row], workers: int = 4) -> list[float]:
    """CPU-bound work in threads: limited by the GIL."""
    return _risk_in_executor(ThreadPoolExecutor, rows, workers)


def risk_scores_processes(rows: Sequence[Row], workers: int = 4) -> list[float]:
    """CPU-bound work in processes: real parallelism, but data has to be pickled."""
    return _risk_in_executor(ProcessPoolExecutor, rows, workers)


# ---------------------------------------------------------------------------
# I/O: reading several journals in parallel
# ---------------------------------------------------------------------------


def _read_with_latency(path: Path, latency: float) -> Counter[int]:
    if latency:
        time.sleep(latency)  # e.g. a network share or object storage
    return read_journal(path)


def read_journals_sequential(paths: Sequence[Path], latency: float = 0.0) -> Counter[int]:
    total: Counter[int] = Counter()
    for path in paths:
        total.update(_read_with_latency(path, latency))
    return total


def read_journals_threaded(
    paths: Sequence[Path], workers: int = 4, latency: float = 0.0
) -> Counter[int]:
    total: Counter[int] = Counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for part in executor.map(lambda path: _read_with_latency(path, latency), paths):
            total.update(part)
    return total


# ---------------------------------------------------------------------------
# Race condition on a shared in-memory stock
# ---------------------------------------------------------------------------


class InMemoryStock:
    """Shared stock of one product modified by several threads."""

    def __init__(self, quantity: int) -> None:
        self.quantity = quantity
        self.written_off = 0
        self.rejected = 0
        self._lock = threading.Lock()

    def write_off_unsafe(self, amount: int) -> bool:
        """check-then-act without synchronization: two threads can sell the same items."""
        current = self.quantity
        if current < amount:
            self.rejected += 1
            return False
        time.sleep(0)  # give other threads a chance to run between the read and the write
        self.quantity = current - amount
        self.written_off += amount
        return True

    def write_off_safe(self, amount: int) -> bool:
        """The whole read-check-write is one critical section."""
        with self._lock:
            if self.quantity < amount:
                self.rejected += 1
                return False
            self.quantity -= amount
            self.written_off += amount
            return True


def run_concurrent_write_offs(
    stock: InMemoryStock, safe: bool, threads: int = 8, attempts: int = 200
) -> InMemoryStock:
    operation = stock.write_off_safe if safe else stock.write_off_unsafe
    barrier = threading.Barrier(threads)

    def worker() -> None:
        barrier.wait()  # start all threads at the same moment
        for _ in range(attempts):
            operation(1)

    pool = [threading.Thread(target=worker) for _ in range(threads)]
    for thread in pool:
        thread.start()
    for thread in pool:
        thread.join()
    return stock


# ---------------------------------------------------------------------------
# Caching of warehouse statistics with invalidation after a stock movement
# ---------------------------------------------------------------------------


class CachedStockStatistics:
    """Statistics are cached by data version; every stock movement increments the version."""

    def __init__(self, arrays: CatalogArrays, maxsize: int = 8) -> None:
        self._arrays = arrays
        self._version = 0
        self._lock = threading.Lock()
        self._cached = lru_cache(maxsize=maxsize)(self._compute)

    def _compute(self, version: int) -> StockStatistics:
        return catalog_statistics_numpy(self._arrays)

    @property
    def version(self) -> int:
        return self._version

    def statistics(self) -> StockStatistics:
        with self._lock:
            return self._cached(self._version)

    def apply_movement(self, index: int, delta: int) -> None:
        with self._lock:
            new_quantity = self._arrays.quantities[index] + delta
            if new_quantity < 0:
                raise ValueError("write-off exceeds stock")
            self._arrays.quantities[index] = new_quantity
            self._version += 1  # invalidation: the next call uses a new cache key

    def cache_info(self) -> tuple[int, int]:
        info = self._cached.cache_info()
        return info.hits, info.misses
