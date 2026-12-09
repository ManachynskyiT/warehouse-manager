"""Building the streaming pipeline: source -> clean -> parse -> validate -> transform."""

import csv
import logging
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import replace
from itertools import islice
from pathlib import Path

from warehouse_manager.streaming.parsers import (
    PipelineStats,
    StockRecord,
    parse_lines,
    validate_records,
)
from warehouse_manager.streaming.readers import clean_lines, read_lines

logger = logging.getLogger(__name__)


def read_movements(path: Path) -> Iterator[tuple[str, int]]:
    """Stream of stock movements: (code, delta). Receipt is +, write-off is -."""
    for line in islice(clean_lines(read_lines(path)), 1, None):
        code, operation, quantity = (part.strip() for part in line.split(","))
        amount = int(quantity)
        yield code, amount if operation == "receipt" else -amount


def aggregate_movements(movements: Iterable[tuple[str, int]]) -> dict[str, int]:
    """Net quantity change for every product code."""
    deltas: defaultdict[str, int] = defaultdict(int)
    for code, delta in movements:
        deltas[code] += delta
    return dict(deltas)


def apply_movements(
    records: Iterable[StockRecord],
    deltas: dict[str, int],
    stats: PipelineStats | None = None,
) -> Iterator[StockRecord]:
    """Transformation stage: apply receipts/write-offs to the stream of positions.

    A write-off that would make the stock negative is rejected and counted as invalid.
    """
    for record in records:
        delta = deltas.get(record.code, 0)
        if delta == 0:
            yield record
            continue
        new_quantity = record.quantity + delta
        if new_quantity < 0:
            if stats is not None:
                stats.add_error(f"{record.code}: write-off exceeds stock ({record.quantity})")
            yield record
            continue
        yield replace(record, quantity=new_quantity)


def build_pipeline(
    path: Path,
    stats: PipelineStats,
    movements_path: Path | None = None,
) -> Iterator[StockRecord]:
    """Compose all lazy stages. Nothing is read until the result is iterated."""
    lines = clean_lines(read_lines(path))
    rows = parse_lines(lines)
    records = validate_records(rows, stats)
    if movements_path is not None:
        deltas = aggregate_movements(read_movements(movements_path))
        records = apply_movements(records, deltas, stats)
    return records


def batched(items: Iterable[StockRecord], size: int) -> Iterator[list[StockRecord]]:
    """Batch processing: yield lists of at most `size` records."""
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


def export_stream(records: Iterable[StockRecord], path: Path) -> int:
    """Streaming export to a new CSV file; returns the number of written rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["code", "name", "quantity", "price", "category", "value"])
        for record in records:
            writer.writerow(
                [
                    record.code,
                    record.name,
                    record.quantity,
                    record.price,
                    record.category,
                    round(record.value, 2),
                ]
            )
            written += 1
    logger.info("exported %s rows to %s", written, path)
    return written
