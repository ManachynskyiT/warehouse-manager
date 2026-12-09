"""Parsing and validation stages of the streaming pipeline."""

import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

FIELDS: tuple[str, ...] = ("code", "name", "quantity", "price", "category")


@dataclass(frozen=True, slots=True)
class StockRecord:
    """A validated stock position."""

    code: str
    name: str
    quantity: int
    price: float
    category: str

    @property
    def value(self) -> float:
        return self.quantity * self.price


@dataclass
class PipelineStats:
    """Counters of valid / invalid records collected while the stream is consumed."""

    valid: int = 0
    invalid: int = 0
    errors: list[str] = field(default_factory=list)
    max_errors_kept: int = 20

    def add_error(self, message: str) -> None:
        self.invalid += 1
        if len(self.errors) < self.max_errors_kept:
            self.errors.append(message)


def parse_lines(lines: Iterable[str]) -> Iterator[dict[str, str]]:
    """Parsing stage: split a CSV line into a dict of raw string fields."""
    for line in lines:
        parts = [part.strip() for part in line.split(",")]
        if parts[0] == "code":
            continue  # header line
        if len(parts) != len(FIELDS):
            yield {"_raw": line}
            continue
        yield dict(zip(FIELDS, parts, strict=True))


def validate_records(
    rows: Iterable[dict[str, str]],
    stats: PipelineStats | None = None,
) -> Iterator[StockRecord]:
    """Streaming validation of quantity and price; invalid rows are counted and skipped."""
    stats = stats if stats is not None else PipelineStats()
    for row in rows:
        if "_raw" in row:
            stats.add_error(f"wrong number of fields: {row['_raw']!r}")
            continue
        try:
            quantity = int(row["quantity"])
            price = float(row["price"])
        except ValueError:
            stats.add_error(f"{row['code']}: quantity/price is not a number")
            continue
        if not row["code"] or not row["name"]:
            stats.add_error(f"{row}: empty code or name")
            continue
        if quantity < 0 or price < 0:
            stats.add_error(f"{row['code']}: negative quantity or price")
            continue
        stats.valid += 1
        yield StockRecord(row["code"], row["name"], quantity, price, row["category"])
    logger.debug("validation finished: %s valid, %s invalid", stats.valid, stats.invalid)
