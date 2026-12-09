"""Aggregation stage: single-pass statistics over a stream of records."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import accumulate, groupby, pairwise

from warehouse_manager.streaming.parsers import StockRecord


@dataclass
class StockSummary:
    positions: int = 0
    total_quantity: int = 0
    total_value: float = 0.0
    min_price: float | None = None
    max_price: float | None = None


def summarize(records: Iterable[StockRecord]) -> StockSummary:
    """Streaming aggregation in O(1) memory: total value, min/max price."""
    summary = StockSummary()
    for record in records:
        summary.positions += 1
        summary.total_quantity += record.quantity
        summary.total_value += record.value
        if summary.min_price is None or record.price < summary.min_price:
            summary.min_price = record.price
        if summary.max_price is None or record.price > summary.max_price:
            summary.max_price = record.price
    return summary


def running_total_value(records: Iterable[StockRecord]) -> Iterator[float]:
    """Cumulative warehouse value after every record (itertools.accumulate)."""
    return accumulate(record.value for record in records)


def count_runs_by_category(records: Iterable[StockRecord]) -> Iterator[tuple[str, int]]:
    """Length of consecutive runs of the same category (itertools.groupby).

    groupby() groups only ADJACENT equal keys, so the input should be sorted by category.
    """
    for category, group in groupby(records, key=lambda record: record.category):
        yield category, sum(1 for _ in group)


def find_adjacent_duplicates(records: Iterable[StockRecord]) -> Iterator[str]:
    """Codes that appear twice in a row (itertools.pairwise) — a data quality check."""
    for previous, current in pairwise(records):
        if previous.code == current.code:
            yield current.code
