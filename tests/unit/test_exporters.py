"""Exporters and the atomic file writer (tmp_path keeps the repository clean)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.conftest import ItemFactory
from warehouse_manager.exceptions import ExportError, RecordValidationError
from warehouse_manager.exporters import AtomicFileWriter, JsonExporter, export_errors_csv
from warehouse_manager.models import WarehouseItem


def test_json_export(tmp_path: Path, make_item: ItemFactory) -> None:
    path = tmp_path / "out" / "stock.json"
    count = JsonExporter().export([make_item("P-001", price=10.5, quantity=2)], path)
    assert count == 1
    assert json.loads(path.read_text(encoding="utf-8")) == [
        {
            "code": "P-001",
            "name": "Laptop",
            "quantity": 2,
            "price": 10.5,
            "category": "electronics",
            "minimum_stock": 5,
        }
    ]


def test_atomic_writer_keeps_previous_file_on_error(tmp_path: Path) -> None:
    path = tmp_path / "stock.json"
    path.write_text("previous", encoding="utf-8")

    with pytest.raises(RuntimeError), AtomicFileWriter(path) as file:
        file.write("half-written")
        raise RuntimeError("crash in the middle of export")

    assert path.read_text(encoding="utf-8") == "previous"
    assert not path.with_name("stock.json.tmp").exists()


def test_atomic_writer_creates_backup(tmp_path: Path) -> None:
    path = tmp_path / "stock.json"
    path.write_text("v1", encoding="utf-8")
    with AtomicFileWriter(path, backup=True) as file:
        file.write("v2")
    assert path.read_text(encoding="utf-8") == "v2"
    assert (tmp_path / "stock.json.bak").read_text(encoding="utf-8") == "v1"


def test_export_failure_is_wrapped(tmp_path: Path, make_item: ItemFactory) -> None:
    def broken_items() -> Iterator[WarehouseItem]:
        yield make_item()
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        JsonExporter().export(broken_items(), tmp_path / "stock.json")

    blocker = tmp_path / "file"
    blocker.write_text("not a directory", encoding="utf-8")
    with pytest.raises(ExportError):
        JsonExporter().export([make_item()], blocker / "stock.json")


def test_errors_csv(tmp_path: Path) -> None:
    errors = [RecordValidationError(5, "quantity must be >= 0", {"code": "P-1"})]
    path = tmp_path / "errors.csv"
    assert export_errors_csv(errors, path) == 1
    assert "line 5: quantity must be >= 0" in path.read_text(encoding="utf-8")
