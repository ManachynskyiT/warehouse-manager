"""Exporters and the atomic-write context manager."""

import csv
import json
import os
import shutil
from collections.abc import Iterable
from pathlib import Path
from types import TracebackType
from typing import IO, Any, Protocol

from warehouse_manager.dto import item_to_payload
from warehouse_manager.exceptions import ExportError, RecordValidationError
from warehouse_manager.models import WarehouseItem


class AtomicFileWriter:
    """Context manager: write to `<name>.tmp`, then atomically replace the target.

    If an exception happens inside the `with` block the temporary file is removed and the
    previous version of the target file stays untouched.
    """

    def __init__(self, path: Path, backup: bool = False, encoding: str = "utf-8") -> None:
        self.path = path
        self.tmp_path = path.with_name(path.name + ".tmp")
        self.backup = backup
        self.encoding = encoding
        self._file: IO[str] | None = None

    def __enter__(self) -> IO[str]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.tmp_path.open("w", encoding=self.encoding, newline="")
        return self._file

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        assert self._file is not None
        self._file.close()
        if exc_type is not None:
            self.tmp_path.unlink(missing_ok=True)
            return  # returning None does not suppress the exception
        if self.backup and self.path.exists():
            shutil.copy2(self.path, self.path.with_name(self.path.name + ".bak"))
        os.replace(self.tmp_path, self.path)  # atomic on the same file system


class Exporter(Protocol):
    def export(self, items: Iterable[WarehouseItem], path: Path) -> int: ...


class JsonExporter:
    """Export stock positions to a JSON array (atomic)."""

    def __init__(self, backup: bool = False) -> None:
        self.backup = backup

    def export(self, items: Iterable[WarehouseItem], path: Path) -> int:
        payloads = [item_to_payload(item) for item in items]
        try:
            with AtomicFileWriter(path, backup=self.backup) as file:
                json.dump(payloads, file, ensure_ascii=False, indent=2)
        except OSError as error:
            raise ExportError(f"Cannot write {path}") from error
        return len(payloads)


def export_summary(summary: dict[str, Any], path: Path) -> None:
    try:
        with AtomicFileWriter(path) as file:
            json.dump(summary, file, ensure_ascii=False, indent=2)
    except OSError as error:
        raise ExportError(f"Cannot write {path}") from error


def export_errors_csv(errors: Iterable[RecordValidationError], path: Path) -> int:
    """Separate CSV with rejected records for manual correction."""
    count = 0
    with AtomicFileWriter(path) as file:
        writer = csv.writer(file)
        writer.writerow(["line", "error", "record"])
        for error in errors:
            writer.writerow([error.line_number, str(error), json.dumps(error.record)])
            count += 1
    return count
