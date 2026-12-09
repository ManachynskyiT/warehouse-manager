"""Lab 03 module: iterators, generators and the lazy pipeline."""

from itertools import islice
from pathlib import Path

import pytest

from warehouse_manager.streaming import analytics, filters
from warehouse_manager.streaming.iterators import BatchIterator, CodeRange, flatten, infinite_codes
from warehouse_manager.streaming.parsers import PipelineStats, StockRecord
from warehouse_manager.streaming.pipeline import batched, build_pipeline, export_stream
from warehouse_manager.streaming.readers import read_many, write_dataset

CSV = """code,name,quantity,price,category
# comment line
P-001,Laptop,12,100.0,electronics

P-002,Mouse,3,10.0,accessories
P-003,Broken,-1,5.0,office
P-004,Cable,x,5.0,office
P-005,Missing fields
"""


@pytest.fixture
def stock_file(tmp_path: Path) -> Path:
    path = tmp_path / "input.csv"
    path.write_text(CSV, encoding="utf-8")
    return path


@pytest.fixture
def movements_file(tmp_path: Path) -> Path:
    path = tmp_path / "movements.csv"
    path.write_text(
        "code,operation,quantity\nP-002,receipt,7\nP-001,write-off,2\nP-002,write-off,20\n",
        encoding="utf-8",
    )
    return path


def test_code_range_can_be_iterated_twice() -> None:
    codes = CodeRange(1, 3)
    assert list(codes) == ["P-0000001", "P-0000002"]
    assert list(codes) == ["P-0000001", "P-0000002"]


def test_iterator_is_exhausted_after_one_pass() -> None:
    iterator = iter(CodeRange(1, 2))
    assert list(iterator) == ["P-0000001"]
    assert list(iterator) == []


def test_batch_iterator_and_invalid_size() -> None:
    assert list(BatchIterator("abcde", 2)) == [["a", "b"], ["c", "d"], ["e"]]
    with pytest.raises(ValueError):
        BatchIterator([], 0)


def test_infinite_generator_with_islice_and_flatten() -> None:
    assert list(islice(infinite_codes("N"), 2)) == ["N-0000001", "N-0000002"]
    assert list(flatten({"a": ["b", {"c": None}], "d": None})) == ["b", "c", "d"]


def test_pipeline_validates_and_counts(stock_file: Path) -> None:
    stats = PipelineStats()
    records = list(build_pipeline(stock_file, stats))
    assert [record.code for record in records] == ["P-001", "P-002"]
    assert (stats.valid, stats.invalid) == (2, 3)


def test_pipeline_is_lazy(stock_file: Path) -> None:
    stats = PipelineStats()
    pipeline = build_pipeline(stock_file, stats)
    assert stats.valid == 0  # nothing has been read yet
    next(pipeline)
    assert stats.valid == 1


def test_movements_are_applied_and_overdraft_rejected(
    stock_file: Path, movements_file: Path
) -> None:
    stats = PipelineStats()
    records = {r.code: r for r in build_pipeline(stock_file, stats, movements_file)}
    assert records["P-001"].quantity == 10
    assert records["P-002"].quantity == 3  # 3 + 7 - 20 < 0 -> rejected, stock unchanged
    assert any("exceeds stock" in error for error in stats.errors)


def test_summary_and_filters(stock_file: Path) -> None:
    summary = analytics.summarize(build_pipeline(stock_file, PipelineStats()))
    assert summary.total_value == pytest.approx(12 * 100.0 + 3 * 10.0)
    assert (summary.min_price, summary.max_price) == (10.0, 100.0)
    low = filters.filter_low_stock(build_pipeline(stock_file, PipelineStats()), 5)
    assert [r.code for r in low] == ["P-002"]
    assert filters.find_by_code(build_pipeline(stock_file, PipelineStats()), "P-404") is None


def test_itertools_based_analytics() -> None:
    records = [
        StockRecord("P-001", "A", 1, 10.0, "office"),
        StockRecord("P-001", "A", 1, 10.0, "office"),
        StockRecord("P-002", "B", 2, 5.0, "network"),
    ]
    assert list(analytics.running_total_value(records)) == [10.0, 20.0, 30.0]
    assert list(analytics.count_runs_by_category(records)) == [("office", 2), ("network", 1)]
    assert list(analytics.find_adjacent_duplicates(records)) == ["P-001"]
    assert list(filters.filter_category(records, "network")) == [records[2]]
    assert [len(batch) for batch in batched(records, 2)] == [2, 1]


def test_streaming_export_and_multi_file_reading(tmp_path: Path) -> None:
    first = write_dataset(tmp_path / "a.csv", 3)
    second = write_dataset(tmp_path / "b.csv", 2, invalid_every=2)
    lines = list(read_many([first, second]))
    assert len(lines) == 5

    records = build_pipeline(first, PipelineStats())
    assert export_stream(records, tmp_path / "out" / "export.csv") == 3
    assert (tmp_path / "out" / "export.csv").read_text().startswith("code,name,quantity")
