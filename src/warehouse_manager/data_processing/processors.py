"""Search, indexing, filtering and grouping of product records."""

from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterable
from typing import Any

from warehouse_manager.data_processing.data import ProductRecord

Predicate = Callable[[ProductRecord], bool]

history: deque[tuple[str, str, int]] = deque(maxlen=5)
"""History of the last stock operations: (operation, code, quantity)."""


def find_linear(records: list[ProductRecord], code: str) -> ProductRecord | None:
    """Linear search by code: O(n)."""
    for record in records:
        if record["code"] == code:
            return record
    return None


def create_index(records: list[ProductRecord]) -> dict[str, ProductRecord]:
    """dict-index by product code. Building is O(n), lookup is O(1) on average."""
    return {record["code"]: record for record in records}


def get_categories(records: Iterable[ProductRecord]) -> set[str]:
    """Unique categories (set comprehension)."""
    return {record["category"] for record in records}


def filter_items(records: Iterable[ProductRecord], predicate: Predicate) -> list[ProductRecord]:
    """Universal filter: keep records for which predicate(record) is True."""
    return [record for record in records if predicate(record)]


def filter_by(records: Iterable[ProductRecord], **criteria: Any) -> list[ProductRecord]:
    """Filter by exact field values, e.g. filter_by(records, category="office")."""
    return [
        record
        for record in records
        if all(record.get(field) == value for field, value in criteria.items())
    ]


def create_low_stock_filter(threshold: int) -> Predicate:
    """Closure: returns a predicate that remembers `threshold`."""

    def is_low_stock(record: ProductRecord) -> bool:
        return int(record["quantity"]) < threshold

    return is_low_stock


def create_price_range_filter(price_range: tuple[float, float]) -> Predicate:
    """Closure with a tuple (min_price, max_price)."""
    minimum, maximum = price_range

    def in_range(record: ProductRecord) -> bool:
        return minimum <= float(record["price"]) <= maximum

    return in_range


def group_by_category(records: Iterable[ProductRecord]) -> dict[str, list[ProductRecord]]:
    """Group records by category using defaultdict."""
    groups: defaultdict[str, list[ProductRecord]] = defaultdict(list)
    for record in records:
        groups[record["category"]].append(record)
    return dict(groups)


def group_nested(
    records: Iterable[ProductRecord],
    threshold: int,
) -> dict[str, dict[str, list[str]]]:
    """Nested grouping: category -> stock level ("low"/"normal") -> product codes."""
    result: defaultdict[str, defaultdict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for record in records:
        level = "low" if record["quantity"] < threshold else "normal"
        result[record["category"]][level].append(record["code"])
    return {category: dict(levels) for category, levels in result.items()}


def count_by_category(records: Iterable[ProductRecord]) -> Counter[str]:
    """Number of positions in every category (Counter)."""
    return Counter(record["category"] for record in records)


def register_operation(
    index: dict[str, ProductRecord],
    operation: str,
    code: str,
    quantity: int,
) -> ProductRecord:
    """Apply a receipt/write-off to a record and remember it in the history deque."""
    if quantity <= 0:
        raise ValueError("Quantity must be positive")
    record = index[code]
    if operation == "receipt":
        record["quantity"] += quantity
    elif operation == "write-off":
        if quantity > record["quantity"]:
            raise ValueError(f"Insufficient stock for {code}: {record['quantity']} available")
        record["quantity"] -= quantity
    else:
        raise ValueError(f"Unknown operation {operation!r}")
    history.append((operation, code, quantity))
    return record
