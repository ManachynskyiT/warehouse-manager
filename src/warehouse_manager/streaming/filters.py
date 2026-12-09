"""Lazy filtering and search stages."""

from collections.abc import Iterable, Iterator

from warehouse_manager.streaming.parsers import StockRecord


def filter_low_stock(records: Iterable[StockRecord], threshold: int) -> Iterator[StockRecord]:
    """Lazy filter: positions whose quantity is below the threshold (generator expression)."""
    return (record for record in records if record.quantity < threshold)


def filter_category(records: Iterable[StockRecord], category: str) -> Iterator[StockRecord]:
    for record in records:
        if record.category == category:
            yield record


def find_by_code(records: Iterable[StockRecord], code: str) -> StockRecord | None:
    """Lazy search with early termination: stops reading as soon as the code is found."""
    return next((record for record in records if record.code == code), None)
