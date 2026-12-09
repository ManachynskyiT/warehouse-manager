"""Aggregation, sorting and statistics of product records."""

from collections.abc import Callable, Iterable
from functools import reduce
from typing import Any

from warehouse_manager.data_processing.data import ProductRecord
from warehouse_manager.data_processing.decorators import log_call, measure_time

Stage = Callable[[list[ProductRecord]], list[ProductRecord]]


def record_value(record: ProductRecord) -> float:
    return float(record["quantity"]) * float(record["price"])


@measure_time
def calculate_total_value(records: Iterable[ProductRecord]) -> float:
    """Total warehouse value (generator expression inside sum)."""
    return sum(record_value(record) for record in records)


def calculate_average_price(records: list[ProductRecord]) -> float:
    if not records:
        return 0.0
    return sum(float(record["price"]) for record in records) / len(records)


def find_most_valuable(records: list[ProductRecord]) -> ProductRecord | None:
    """Position with the biggest total value (max + lambda)."""
    if not records:
        return None
    return max(records, key=lambda record: record_value(record))


def price_range(records: list[ProductRecord]) -> tuple[float, float]:
    """(min_price, max_price) as a tuple."""
    if not records:
        return (0.0, 0.0)
    prices = [float(record["price"]) for record in records]
    return (min(prices), max(prices))


def sort_items(
    records: Iterable[ProductRecord],
    key: Callable[[ProductRecord], Any],
    reverse: bool = False,
) -> list[ProductRecord]:
    """Universal sorting with an arbitrary key function."""
    return sorted(records, key=key, reverse=reverse)


def sort_by_field(
    records: Iterable[ProductRecord], field: str, reverse: bool = False
) -> list[ProductRecord]:
    return sort_items(records, key=lambda record: record[field], reverse=reverse)


def value_by_category(groups: dict[str, list[ProductRecord]]) -> dict[str, float]:
    """Total value of every category (dict comprehension)."""
    return {category: round(sum(map(record_value, items)), 2) for category, items in groups.items()}


def total_quantity(*records: ProductRecord) -> int:
    """Sum quantities of any number of records passed positionally (*args)."""
    return sum(int(record["quantity"]) for record in records)


def create_record(**fields: Any) -> ProductRecord:
    """Create a new product record from keyword arguments (**kwargs) with defaults."""
    record: ProductRecord = {"category": "general", "quantity": 0, "price": 0.0}
    record.update(fields)
    missing = {"code", "name"} - record.keys()
    if missing:
        raise ValueError(f"Missing required fields: {sorted(missing)}")
    return record


def pipeline(*stages: Stage) -> Stage:
    """Compose processing stages into a single function (left to right)."""

    def run(records: list[ProductRecord]) -> list[ProductRecord]:
        return reduce(lambda data, stage: stage(data), stages, records)

    return run


@log_call(prefix="SUMMARY")
def build_summary(records: list[ProductRecord], threshold: int) -> dict[str, Any]:
    """Summary of the warehouse, ready for export to JSON."""
    most_valuable = find_most_valuable(records)
    return {
        "positions": len(records),
        "total_value": round(calculate_total_value(records), 2),
        "average_price": round(calculate_average_price(records), 2),
        "price_range": price_range(records),
        "low_stock": [record["code"] for record in records if record["quantity"] < threshold],
        "most_valuable": most_valuable["code"] if most_valuable else None,
    }
