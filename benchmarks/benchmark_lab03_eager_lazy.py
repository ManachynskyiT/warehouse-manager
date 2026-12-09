"""Lab 03 experiment: eager (lists) vs lazy (generators) processing of a large CSV.

Run: python benchmarks/benchmark_lab03_eager_lazy.py
"""

import tempfile
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path

from warehouse_manager.streaming.analytics import summarize
from warehouse_manager.streaming.filters import filter_low_stock, find_by_code
from warehouse_manager.streaming.parsers import (
    PipelineStats,
    StockRecord,
    parse_lines,
    validate_records,
)
from warehouse_manager.streaming.pipeline import build_pipeline
from warehouse_manager.streaming.readers import write_dataset

SIZES = (10_000, 100_000, 500_000)
THRESHOLD = 5


def eager_low_stock(path: Path) -> list[StockRecord]:
    """Every stage materializes a full list in memory."""
    with path.open(encoding="utf-8") as file:
        lines = file.read().splitlines()
    cleaned = [line.strip() for line in lines if line.strip()]
    rows = list(parse_lines(cleaned))
    records = list(validate_records(rows, PipelineStats()))
    return [record for record in records if record.quantity < THRESHOLD]


def lazy_low_stock(path: Path) -> list[StockRecord]:
    """Generators: one record at a time travels through the pipeline."""
    return list(filter_low_stock(build_pipeline(path, PipelineStats()), THRESHOLD))


def eager_first(path: Path) -> StockRecord:
    return eager_low_stock(path)[0]


def lazy_first(path: Path) -> StockRecord:
    return next(filter_low_stock(build_pipeline(path, PipelineStats()), THRESHOLD))


def timed(func: Callable[[Path], object], path: Path) -> float:
    start = time.perf_counter()
    func(path)
    return time.perf_counter() - start


def peak_memory_mb(func: Callable[[Path], object], path: Path) -> float:
    tracemalloc.start()
    func(path)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak / 1024 / 1024


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        print(
            "Records | Eager time, s | Lazy time, s | Eager peak, MB | Lazy peak, MB | "
            "Eager first, s | Lazy first, s"
        )
        for size in SIZES:
            path = write_dataset(Path(tmp) / f"stock_{size}.csv", size)
            assert eager_low_stock(path) == lazy_low_stock(path)  # same result
            print(
                f"{size:>7} | {timed(eager_low_stock, path):>13.3f} | "
                f"{timed(lazy_low_stock, path):>12.3f} | "
                f"{peak_memory_mb(eager_low_stock, path):>14.2f} | "
                f"{peak_memory_mb(lazy_low_stock, path):>13.2f} | "
                f"{timed(eager_first, path):>14.4f} | {timed(lazy_first, path):>13.5f}"
            )

        path = Path(tmp) / "stock_500000.csv"
        print("\nEarly termination: search P-0000100 in 500 000 records")
        start = time.perf_counter()
        eager_records = list(validate_records(parse_lines(path.read_text().splitlines())))
        eager_found = next(r for r in eager_records if r.code == "P-0000100")
        eager_time = time.perf_counter() - start
        start = time.perf_counter()
        lazy_found = find_by_code(build_pipeline(path, PipelineStats()), "P-0000100")
        lazy_time = time.perf_counter() - start
        assert eager_found == lazy_found
        print(f"  eager: {eager_time:.4f} s, lazy: {lazy_time:.6f} s")

        summary = summarize(build_pipeline(path, PipelineStats()))
        print(f"  streaming total value of 500 000 records: {summary.total_value:.2f}")


if __name__ == "__main__":
    main()
