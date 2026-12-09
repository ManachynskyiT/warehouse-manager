"""Lab 09 experiments: profiling, threads vs processes vs NumPy, I/O, race condition, caching.

Run: python benchmarks/benchmark_lab09.py            (several minutes)
     python benchmarks/benchmark_lab09.py --quick    (small sizes, for a smoke test)
Results: benchmarks/results/benchmark_results.csv and Markdown tables on stdout.
"""

import argparse
import csv
import os
import platform
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from warehouse_manager.analytics import (
    CatalogArrays,
    build_report_baseline,
    catalog_statistics_numpy,
    catalog_statistics_python,
    generate_catalog,
    generate_journal,
    movement_statistics_numpy,
    movement_statistics_python,
    risk_rows,
    risk_scores_numpy,
    risk_scores_python,
    write_journal,
)
from warehouse_manager.parallel import (
    CachedStockStatistics,
    InMemoryStock,
    read_journals_sequential,
    read_journals_threaded,
    risk_scores_processes,
    risk_scores_threads,
    run_concurrent_write_offs,
)
from warehouse_manager.profiling import (
    Measurement,
    measure_peak_memory,
    measure_time,
    profile_call,
    speedup,
)

RESULTS = Path(__file__).parent / "results" / "benchmark_results.csv"
REPEATS = 5
WORKERS = (1, 2, 4, 8)


def header(title: str) -> None:
    print(f"\n## {title}\n")


def experiment_profile(size: int, journal_size: int) -> None:
    header(f"1. cProfile: build_report_baseline ({size:,} products, {journal_size:,} movements)")
    catalog = generate_catalog(size)
    journal = generate_journal(journal_size, size)
    _, stats, text = profile_call(build_report_baseline, catalog, journal)
    print("```")
    print(text.strip())
    print("```")
    total = stats.total_tt  # type: ignore[attr-defined]
    entries = stats.stats  # type: ignore[attr-defined]
    for (_, _, name), (_, _, _, cumulative, _) in entries.items():
        if name in {
            "risk_scores_python",
            "catalog_statistics_python",
            "movement_statistics_python",
            "low_stock_indices_python",
        }:
            print(f"- {name}: {cumulative:.3f} s ({cumulative / total:.0%} of total)")
    _, peak = measure_peak_memory(build_report_baseline, catalog, journal)
    print(f"- peak memory of the whole report (tracemalloc): {peak:.1f} MB")


def experiment_risk(sizes: tuple[int, ...], writer: "csv._writer") -> None:
    header("2. Bottleneck optimization: stock-out risk (CPU-bound)")
    print(
        "| Dataset | Method | Workers | Run 1 | Run 2 | Run 3 | Run 4 | Run 5 | Mean, s | Speedup |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|")
    for size in sizes:
        catalog = generate_catalog(size)
        rows = risk_rows(catalog)
        arrays = CatalogArrays.from_catalog(catalog)
        expected = risk_scores_python(rows)

        methods: list[tuple[str, str, Callable[[], object]]] = [
            ("Sequential", "1", lambda: risk_scores_python(rows))
        ]
        for workers in WORKERS:
            methods.append(
                ("Threads", str(workers), lambda w=workers: risk_scores_threads(rows, w))
            )
        for workers in WORKERS:
            methods.append(
                ("Processes", str(workers), lambda w=workers: risk_scores_processes(rows, w))
            )
        methods.append(("NumPy", "-", lambda: risk_scores_numpy(arrays)))

        # correctness of every optimized version
        assert risk_scores_threads(rows, 4) == expected
        assert risk_scores_processes(rows, 4) == expected
        assert np.allclose(risk_scores_numpy(arrays), expected)

        # Runs are interleaved (round-robin over methods), so that background load and CPU
        # frequency changes (hybrid P/E cores, turbo) affect every method equally.
        runs_by_method: list[list[float]] = [[] for _ in methods]
        for _ in range(REPEATS):
            for position, (_, _, func) in enumerate(methods):
                runs_by_method[position].extend(measure_time(func, 1).runs)

        baseline_mean = Measurement(runs_by_method[0]).mean
        for (name, workers_label, _), runs_list in zip(methods, runs_by_method, strict=True):
            result = Measurement(runs_list)
            ratio = speedup(baseline_mean, result.mean)
            runs = " | ".join(f"{run:.3f}" for run in result.runs)
            print(
                f"| {size:,} | {name} | {workers_label} | {runs} "
                f"| {result.mean:.3f} | {ratio:.2f} |"
            )
            writer.writerow(
                [
                    "risk",
                    size,
                    name,
                    workers_label,
                    *[f"{r:.5f}" for r in result.runs],
                    f"{result.mean:.5f}",
                    f"{ratio:.3f}",
                ]
            )


def experiment_memory(size: int) -> None:
    header(f"3. Peak memory, {size:,} products (tracemalloc)")
    catalog = generate_catalog(size)
    rows = risk_rows(catalog)
    arrays = CatalogArrays.from_catalog(catalog)
    print("| Method | Peak memory, MB |\n|---|---|")
    for name, func in (
        ("Sequential", lambda: risk_scores_python(rows)),
        ("Threads (4)", lambda: risk_scores_threads(rows, 4)),
        ("Processes (4), parent only", lambda: risk_scores_processes(rows, 4)),
        ("NumPy", lambda: risk_scores_numpy(arrays)),
    ):
        _, peak = measure_peak_memory(func)
        print(f"| {name} | {peak:.2f} |")
    _, list_peak = measure_peak_memory(lambda: [float(q) for q in catalog.quantities])
    _, array_peak = measure_peak_memory(lambda: np.asarray(catalog.quantities, dtype=np.float64))
    print(f"| list[float] of quantities | {list_peak:.2f} |")
    print(f"| np.ndarray float64 of quantities | {array_peak:.2f} |")


def experiment_statistics(sizes: tuple[int, ...], writer: "csv._writer") -> None:
    header("4. Catalog statistics and movement journal: Python vs NumPy")
    print(
        "| Operation | Dataset | Python mean, s | NumPy mean, s | Speedup |\n|---|---|---|---|---|"
    )
    for size in sizes:
        catalog = generate_catalog(size)
        arrays = CatalogArrays.from_catalog(catalog)
        python_stats = catalog_statistics_python(catalog)
        numpy_stats = catalog_statistics_numpy(arrays)
        assert python_stats.total_quantity == numpy_stats.total_quantity
        assert python_stats.low_stock_count == numpy_stats.low_stock_count
        assert np.isclose(python_stats.std_value, numpy_stats.std_value)
        py = measure_time(lambda: catalog_statistics_python(catalog), REPEATS).mean
        vec = measure_time(lambda: catalog_statistics_numpy(arrays), REPEATS).mean
        print(f"| catalog statistics | {size:,} | {py:.4f} | {vec:.5f} | {py / vec:.1f} |")
        writer.writerow(
            ["statistics", size, "NumPy", "-", "", "", "", "", "", f"{vec:.5f}", f"{py / vec:.3f}"]
        )

        journal = generate_journal(size * 2, size)
        indices = np.fromiter((i for i, _ in journal), dtype=np.int64, count=len(journal))
        deltas = np.fromiter((d for _, d in journal), dtype=np.int64, count=len(journal))
        net_py, incoming_py, _ = movement_statistics_python(journal, size)
        net_np, incoming_np, _ = movement_statistics_numpy(indices, deltas, size)
        assert net_py == net_np.tolist() and incoming_py == incoming_np
        py = measure_time(lambda: movement_statistics_python(journal, size), REPEATS).mean
        vec = measure_time(lambda: movement_statistics_numpy(indices, deltas, size), REPEATS).mean
        print(
            f"| movement journal ({size * 2:,} rows) | {size:,} | {py:.4f} | {vec:.5f} | "
            f"{py / vec:.1f} |"
        )


def experiment_journals(files: int, lines: int) -> None:
    header(f"5. Reading {files} movement journals x {lines:,} lines (ThreadPoolExecutor)")
    with tempfile.TemporaryDirectory() as directory:
        paths = [
            write_journal(Path(directory) / f"journal_{n}.csv", generate_journal(lines, 10_000, n))
            for n in range(files)
        ]
        expected = read_journals_sequential(paths)
        print("| Storage | Method | Workers | Mean, s | Speedup |\n|---|---|---|---|---|")
        for label, latency in (("local disk", 0.0), ("simulated network storage, 0.2 s/file", 0.2)):
            base = measure_time(lambda: read_journals_sequential(paths, latency), 3).mean
            print(f"| {label} | Sequential | 1 | {base:.3f} | 1.00 |")
            for workers in (2, 4, 8):
                assert read_journals_threaded(paths, workers, latency) == expected
                mean = measure_time(
                    lambda w=workers: read_journals_threaded(paths, w, latency), 3
                ).mean
                print(f"| {label} | Threads | {workers} | {mean:.3f} | {base / mean:.2f} |")


def experiment_race_condition() -> None:
    header("6. Race condition: 8 threads x 200 write-offs of 1 item, stock = 1000")
    print("| Version | Final quantity | Written off | Rejected | Correct |\n|---|---|---|---|---|")
    for label, safe in (("without Lock", False), ("with Lock", True)):
        stock = run_concurrent_write_offs(InMemoryStock(1000), safe=safe)
        correct = stock.quantity + stock.written_off == 1000 and stock.quantity >= 0
        print(
            f"| {label} | {stock.quantity} | {stock.written_off} | {stock.rejected} | "
            f"{'yes' if correct else 'NO'} |"
        )


def experiment_caching(size: int) -> None:
    header(f"7. Caching of warehouse statistics ({size:,} products)")
    cache = CachedStockStatistics(CatalogArrays.from_catalog(generate_catalog(size)))
    cold = measure_time(cache.statistics, 1).mean
    warm = measure_time(cache.statistics, 100).mean
    before = cache.statistics().total_quantity
    cache.apply_movement(0, 10)  # receipt -> version += 1 -> cache invalidated
    after_movement = measure_time(cache.statistics, 1).mean
    after = cache.statistics().total_quantity
    hits, misses = cache.cache_info()
    print("| Call | Time, ms |\n|---|---|")
    print(f"| cold cache (miss) | {cold * 1000:.3f} |")
    print(f"| warm cache (hit), mean of 100 | {warm * 1000:.5f} |")
    print(f"| after receipt +10 (invalidated -> miss) | {after_movement * 1000:.3f} |")
    print(
        f"\nSpeedup warm/cold: {cold / warm:.0f}x; total_quantity {before} -> {after}; "
        f"hits={hits}, misses={misses}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--only-risk", action="store_true", help="run only experiment 2")
    args = parser.parse_args()
    risk_sizes = (2_000, 5_000) if args.quick else (10_000, 100_000, 300_000)
    stat_sizes = (10_000, 50_000) if args.quick else (10_000, 100_000, 1_000_000)

    print(
        f"# Lab 09 benchmark\n\n{platform.platform()}, Python {platform.python_version()}, "
        f"CPU cores: {os.cpu_count()}, NumPy {np.__version__}"
    )
    start = time.perf_counter()
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "experiment",
                "data_size",
                "method",
                "workers",
                "run1",
                "run2",
                "run3",
                "run4",
                "run5",
                "mean_s",
                "speedup",
            ]
        )
        if args.only_risk:
            experiment_risk(risk_sizes, writer)
            return
        experiment_profile(20_000 if args.quick else 100_000, 50_000 if args.quick else 500_000)
        experiment_risk(risk_sizes, writer)
        experiment_memory(risk_sizes[1])
        experiment_statistics(stat_sizes, writer)
    experiment_journals(8, 20_000 if args.quick else 100_000)
    experiment_race_condition()
    experiment_caching(stat_sizes[-1])
    print(f"\nTotal benchmark time: {time.perf_counter() - start:.0f} s; CSV: {RESULTS}")


if __name__ == "__main__":
    main()
