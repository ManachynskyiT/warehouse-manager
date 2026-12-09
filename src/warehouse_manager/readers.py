"""Streaming readers of input files. Every reader yields (line_number, raw_row)."""

import csv
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from warehouse_manager.exceptions import InputFileError

REQUIRED_COLUMNS = ("code", "name", "quantity", "price", "category")

RawRow = dict[str, Any]
RowReader = Callable[[Path], Iterator[tuple[int, RawRow]]]


def read_csv_rows(path: Path) -> Iterator[tuple[int, RawRow]]:
    """Read CSV lazily with csv.DictReader; the file is closed by `with` in any case."""
    try:
        with path.open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            missing = set(REQUIRED_COLUMNS) - set(reader.fieldnames or [])
            if missing:
                raise InputFileError(f"{path}: missing columns {sorted(missing)}")
            for row in reader:
                yield reader.line_num, row
    except FileNotFoundError as error:
        raise InputFileError(f"Input file not found: {path}") from error
    except UnicodeDecodeError as error:
        raise InputFileError(f"{path} is not valid UTF-8") from error
    except csv.Error as error:
        raise InputFileError(f"Malformed CSV in {path}: {error}") from error


def read_jsonl_rows(path: Path) -> Iterator[tuple[int, RawRow]]:
    """JSON Lines: one JSON object per line — can be streamed like CSV."""
    try:
        with path.open(encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    yield line_number, json.loads(line)
                except json.JSONDecodeError as error:
                    yield line_number, {"_error": f"invalid JSON: {error.msg}"}
    except FileNotFoundError as error:
        raise InputFileError(f"Input file not found: {path}") from error


def read_json_rows(path: Path) -> Iterator[tuple[int, RawRow]]:
    """JSON array of objects (the whole document has to be parsed at once)."""
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError as error:
        raise InputFileError(f"Input file not found: {path}") from error
    except json.JSONDecodeError as error:
        raise InputFileError(f"Invalid JSON in {path}: {error}") from error
    if not isinstance(data, list):
        raise InputFileError(f"{path}: JSON root must be a list of objects")
    yield from enumerate(data, start=1)


READERS: dict[str, RowReader] = {
    ".csv": read_csv_rows,
    ".jsonl": read_jsonl_rows,
    ".json": read_json_rows,
}


def open_rows(path: Path) -> Iterator[tuple[int, RawRow]]:
    """Choose the reader automatically by file extension."""
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise InputFileError(f"Unsupported input format: {path.suffix}")
    return reader(path)
