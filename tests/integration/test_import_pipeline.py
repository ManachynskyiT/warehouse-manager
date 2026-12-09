"""Integration: config.yaml -> CSV -> validation -> JSON files on disk."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from warehouse_manager.config import load_config
from warehouse_manager.exceptions import RecordValidationError
from warehouse_manager.import_service import StockImporter

pytestmark = pytest.mark.integration


def test_tolerant_import_exports_valid_records(
    config_file: Callable[..., Path], tmp_path: Path
) -> None:
    stats = StockImporter(load_config(config_file(skip_invalid=True))).run()

    assert stats.as_dict() == {
        "processed": 5,
        "valid": 4,
        "invalid": 1,
        "exported": 4,
        "low_stock": 2,
    }
    exported = json.loads((tmp_path / "output" / "stock.json").read_text(encoding="utf-8"))
    assert [row["code"] for row in exported] == ["P-001", "P-002", "P-003", "P-005"]
    low = json.loads((tmp_path / "output" / "low_stock.json").read_text(encoding="utf-8"))
    assert [row["code"] for row in low] == ["P-002", "P-005"]
    assert "quantity is not an integer" in (tmp_path / "output" / "errors.csv").read_text()


def test_strict_import_stops_and_writes_nothing(
    config_file: Callable[..., Path], tmp_path: Path
) -> None:
    importer = StockImporter(load_config(config_file(skip_invalid=False)))
    with pytest.raises(RecordValidationError, match="line 5"):
        importer.run()
    assert importer.stats.valid == 3
    assert not (tmp_path / "output" / "stock.json").exists()


def test_threshold_from_configuration_changes_result(config_file: Callable[..., Path]) -> None:
    stats = StockImporter(load_config(config_file(threshold=20))).run()
    assert stats.low_stock == 3
