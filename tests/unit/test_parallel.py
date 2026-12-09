"""Lab 09: optimized implementations must give the same results as the baseline."""

import threading
from pathlib import Path

import numpy as np
import pytest

from warehouse_manager.analytics import (
    Catalog,
    CatalogArrays,
    build_report_baseline,
    catalog_statistics_numpy,
    catalog_statistics_python,
    generate_catalog,
    generate_journal,
    low_stock_indices_numpy,
    low_stock_indices_python,
    movement_statistics_numpy,
    movement_statistics_python,
    read_journal,
    risk_rows,
    risk_scores_numpy,
    risk_scores_python,
    simulate_stock_risk,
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
    split_into_chunks,
)
from warehouse_manager.profiling import (
    measure_peak_memory,
    measure_time,
    profile_call,
    speedup,
)


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return generate_catalog(2_000, seed=1)


def test_numpy_statistics_equal_python(catalog: Catalog) -> None:
    python = catalog_statistics_python(catalog)
    vectorized = catalog_statistics_numpy(CatalogArrays.from_catalog(catalog))
    assert vectorized.total_quantity == python.total_quantity
    assert vectorized.low_stock_count == python.low_stock_count
    assert vectorized.total_value == pytest.approx(python.total_value)
    assert vectorized.std_value == pytest.approx(python.std_value)


def test_statistics_of_empty_catalog() -> None:
    empty = Catalog([], [], [], [])
    assert catalog_statistics_python(empty).positions == 0
    assert catalog_statistics_numpy(CatalogArrays.from_catalog(empty)).total_value == 0.0


def test_low_stock_indices(catalog: Catalog) -> None:
    arrays = CatalogArrays.from_catalog(catalog)
    assert low_stock_indices_numpy(arrays).tolist() == low_stock_indices_python(catalog)


def test_risk_is_zero_for_large_stock_and_positive_for_shortage() -> None:
    assert simulate_stock_risk(10_000, 5, 1.0) == 0.0
    assert simulate_stock_risk(0, 5, 1.0) > 0


def test_parallel_and_numpy_risk_scores_equal_baseline(catalog: Catalog) -> None:
    rows = risk_rows(catalog)
    expected = risk_scores_python(rows)
    assert risk_scores_threads(rows, workers=3) == expected
    assert risk_scores_processes(rows, workers=2) == expected
    assert np.allclose(risk_scores_numpy(CatalogArrays.from_catalog(catalog)), expected)


@pytest.mark.parametrize("parts", [1, 3, 7, 50])
def test_split_into_chunks_keeps_order_and_items(parts: int) -> None:
    items = list(range(23))
    chunks = split_into_chunks(items, parts)
    assert [x for chunk in chunks for x in chunk] == items
    assert len(chunks) == min(parts, len(items))
    with pytest.raises(ValueError):
        split_into_chunks(items, 0)


def test_movement_statistics_numpy_equal_python() -> None:
    journal = generate_journal(5_000, 100)
    indices = np.array([i for i, _ in journal], dtype=np.int64)
    deltas = np.array([d for _, d in journal], dtype=np.int64)
    net_py, incoming_py, outgoing_py = movement_statistics_python(journal, 100)
    net_np, incoming_np, outgoing_np = movement_statistics_numpy(indices, deltas, 100)
    assert net_np.tolist() == net_py
    assert (incoming_np, outgoing_np) == (incoming_py, outgoing_py)


def test_threaded_journal_reading_equals_sequential(tmp_path: Path) -> None:
    paths = [
        write_journal(tmp_path / f"j{n}.csv", generate_journal(500, 50, seed=n)) for n in range(4)
    ]
    sequential = read_journals_sequential(paths)
    assert read_journals_threaded(paths, workers=3) == sequential
    assert sum(sequential.values()) == sum(sum(read_journal(p).values()) for p in paths)


def test_lock_prevents_overselling() -> None:
    stock = run_concurrent_write_offs(InMemoryStock(100), safe=True, threads=8, attempts=50)
    assert (stock.quantity, stock.written_off, stock.rejected) == (0, 100, 300)


def test_unsafe_version_loses_updates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deterministic race: both threads read the stock before either of them writes it."""
    barrier = threading.Barrier(2)
    monkeypatch.setattr("warehouse_manager.parallel.time.sleep", lambda _: barrier.wait())
    stock = InMemoryStock(100)
    workers = [threading.Thread(target=stock.write_off_unsafe, args=(1,)) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert stock.written_off == 2
    assert stock.quantity == 99  # one write-off was lost


def test_cache_hits_and_invalidation_after_movement(catalog: Catalog) -> None:
    cache = CachedStockStatistics(CatalogArrays.from_catalog(catalog))
    first = cache.statistics()
    assert cache.statistics() is first  # served from the cache
    cache.apply_movement(0, 10)
    second = cache.statistics()
    assert second.total_quantity == first.total_quantity + 10
    assert cache.cache_info() == (1, 2)
    assert cache.version == 1
    with pytest.raises(ValueError):
        cache.apply_movement(0, -1_000_000)


def test_profiling_helpers(catalog: Catalog) -> None:
    journal = generate_journal(1_000, len(catalog))
    report, _, text = profile_call(build_report_baseline, catalog, journal)
    assert "simulate_stock_risk" in text
    assert report["low_stock"] == len(low_stock_indices_python(catalog))
    _, peak = measure_peak_memory(risk_scores_python, risk_rows(catalog))
    assert peak > 0
    measurement = measure_time(lambda: None, repeats=3)
    assert len(measurement.runs) == 3 and measurement.stdev >= 0
    assert speedup(2.0, 0.5) == 4.0
    assert speedup(1.0, 0.0) == float("inf")
