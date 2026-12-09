"""Reliable import of stock data: streaming read -> validate -> export (strict/tolerant)."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from warehouse_manager.config import AppConfig
from warehouse_manager.exceptions import RecordValidationError
from warehouse_manager.exporters import (
    Exporter,
    JsonExporter,
    export_errors_csv,
    export_summary,
)
from warehouse_manager.models import WarehouseItem
from warehouse_manager.readers import open_rows
from warehouse_manager.validators import parse_record

logger = logging.getLogger(__name__)


@dataclass
class ImportStatistics:
    processed: int = 0
    valid: int = 0
    invalid: int = 0
    exported: int = 0
    low_stock: int = 0
    errors: list[RecordValidationError] = field(default_factory=list)

    def as_dict(self) -> dict[str, int]:
        return {
            "processed": self.processed,
            "valid": self.valid,
            "invalid": self.invalid,
            "exported": self.exported,
            "low_stock": self.low_stock,
        }


class StockImporter:
    """skip_invalid=True -> tolerant mode (log and skip); False -> strict mode (fail fast)."""

    def __init__(self, config: AppConfig, exporter: Exporter | None = None) -> None:
        self.config = config
        self.exporter: Exporter = exporter or JsonExporter(backup=True)
        self.stats = ImportStatistics()

    def iter_items(self, path: Path) -> Iterator[WarehouseItem]:
        """Lazily yield valid items. In strict mode the first invalid record stops the import."""
        allowed = self.config.processing.allowed_categories
        seen_codes: set[str] = set()
        for line_number, row in open_rows(path):
            self.stats.processed += 1
            try:
                item = parse_record(line_number, row, allowed)
                if item.code in seen_codes:
                    raise RecordValidationError(line_number, f"duplicate code {item.code}", row)
            except RecordValidationError as error:
                self.stats.invalid += 1
                self.stats.errors.append(error)
                if not self.config.processing.skip_invalid:
                    logger.error("strict mode: %s", error)
                    raise
                logger.warning("skipped invalid record: %s", error)
                continue
            seen_codes.add(item.code)
            self.stats.valid += 1
            yield item

    def run(self) -> ImportStatistics:
        config = self.config
        threshold = config.processing.low_stock_threshold
        logger.info(
            "import started: %s (mode=%s)",
            config.input_path,
            "tolerant" if config.processing.skip_invalid else "strict",
        )
        items: list[WarehouseItem] = []
        low_stock: list[WarehouseItem] = []
        for item in self.iter_items(config.input_path):
            items.append(item)
            if item.quantity < threshold:
                low_stock.append(item)
                logger.warning("low stock: %s has %s item(s)", item.code, item.quantity)
        self.stats.low_stock = len(low_stock)

        self.stats.exported = self.exporter.export(items, config.output_path)
        if config.low_stock_path is not None:
            self.exporter.export(low_stock, config.low_stock_path)
        if config.errors_path is not None and self.stats.errors:
            export_errors_csv(self.stats.errors, config.errors_path)
        export_summary(
            self.stats.as_dict(),
            config.output_path.with_name(config.output_path.stem + "_summary.json"),
        )
        logger.info("import finished: %s", self.stats.as_dict())
        return self.stats
