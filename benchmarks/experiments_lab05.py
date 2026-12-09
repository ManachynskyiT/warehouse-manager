"""Lab 05 experiments: strict vs tolerant, streaming vs eager, chaining, atomic output, config.

Run: python benchmarks/experiments_lab05.py
"""

import csv
import json
import logging
import tempfile
import time
import traceback
import tracemalloc
from collections.abc import Callable, Iterator
from pathlib import Path

from warehouse_manager.config import load_config
from warehouse_manager.exceptions import ConfigurationError, RecordValidationError, WarehouseError
from warehouse_manager.exporters import JsonExporter
from warehouse_manager.import_service import StockImporter
from warehouse_manager.main import run_import
from warehouse_manager.models import WarehouseItem
from warehouse_manager.streaming.readers import write_dataset
from warehouse_manager.validators import parse_record

CONFIG_TEMPLATE = """
version: 1
input:
  path: {input}
output:
  path: out/stock.json
processing:
  skip_invalid: {skip}
  low_stock_threshold: {threshold}
logging:
  level: CRITICAL
"""


def write_config(directory: Path, input_name: str, skip: bool = True, threshold: int = 5) -> Path:
    path = directory / "config.yaml"
    path.write_text(
        CONFIG_TEMPLATE.format(input=input_name, skip=str(skip).lower(), threshold=threshold),
        encoding="utf-8",
    )
    return path


def experiment_strict_vs_tolerant(tmp: Path) -> None:
    print("\n## Experiment 1. Strict vs tolerant (1000 valid + 10 invalid)")
    write_dataset(tmp / "mixed.csv", 1010, invalid_every=101)
    print("| Parameter | Strict | Tolerant |\n|---|---|---|")
    results = {}
    for name, skip in (("strict", False), ("tolerant", True)):
        config = load_config(write_config(tmp, "mixed.csv", skip=skip))
        importer = StockImporter(config)
        try:
            importer.run()
            finish = "normal, exit code 0"
        except RecordValidationError as error:
            finish = f"aborted on {str(error).split(':')[0]}, exit code 4"
        results[name] = (importer.stats, finish)
    strict, tolerant = results["strict"], results["tolerant"]
    for label, attr in (
        ("Processed", "processed"),
        ("Valid", "valid"),
        ("Invalid", "invalid"),
        ("Exported", "exported"),
    ):
        print(f"| {label} | {getattr(strict[0], attr)} | {getattr(tolerant[0], attr)} |")
    print(f"| Application finish | {strict[1]} | {tolerant[1]} |")


def eager_import(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def streaming_import(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file)


def consume_eager(path: Path) -> int:
    return sum(1 for number, row in enumerate(eager_import(path)) if parse_record(number, row))


def consume_streaming(path: Path) -> int:
    return sum(1 for number, row in enumerate(streaming_import(path)) if parse_record(number, row))


def measure(func: Callable[[Path], int], path: Path) -> tuple[float, float]:
    start = time.perf_counter()
    func(path)
    elapsed = time.perf_counter() - start
    tracemalloc.start()
    func(path)  # the generator is fully consumed inside func
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return elapsed, peak / 1024 / 1024


def experiment_streaming_vs_eager(tmp: Path) -> None:
    print("\n## Experiment 2. Streaming vs eager import (read + validate every record)")
    print(
        "| Records | Eager time, s | Streaming time, s | Eager peak RAM, MB | "
        "Streaming peak RAM, MB |\n|---|---|---|---|---|"
    )
    for size in (10_000, 100_000, 500_000):
        path = write_dataset(tmp / f"big_{size}.csv", size)
        eager_time, eager_peak = measure(consume_eager, path)
        stream_time, stream_peak = measure(consume_streaming, path)
        print(
            f"| {size:,} | {eager_time:.3f} | {stream_time:.3f} | {eager_peak:.2f} | "
            f"{stream_peak:.2f} |".replace(",", " ")
        )


def experiment_chaining() -> None:
    print("\n## Experiment 3. Exception chaining")
    row = {"code": "P-001", "name": "Laptop", "quantity": "wrong", "price": "100", "category": ""}
    try:
        parse_record(2, row)
    except RecordValidationError as error:
        print("```")
        print("".join(traceback.format_exception(error)).strip())
        print("```")
        print(f"error.__cause__ = {error.__cause__!r}")


class FailingItems:
    """Iterable that breaks in the middle of the export."""

    def __init__(self, items: list[WarehouseItem]) -> None:
        self.items = items

    def __iter__(self) -> Iterator[WarehouseItem]:
        yield self.items[0]
        raise OSError("disk full (simulated)")


def experiment_atomic_output(tmp: Path) -> None:
    print("\n## Experiment 4. Atomic output")
    config = load_config(write_config(tmp, "mixed.csv"))
    StockImporter(config).run()
    output = config.output_path
    before = output.read_text(encoding="utf-8")
    items = list(StockImporter(config).iter_items(config.input_path))
    try:
        JsonExporter().export(FailingItems(items), output)
    except (OSError, WarehouseError) as error:
        print(f"- export failed with: {error!r}")
    print(f"- previous output unchanged: {output.read_text(encoding='utf-8') == before}")
    print(f"- previous output is valid JSON with {len(json.loads(before))} records")
    print(f"- temporary file removed: {not output.with_name(output.name + '.tmp').exists()}")


def experiment_config_errors(tmp: Path) -> None:
    print("\n## Experiment 5. Configuration errors")
    print("| Case | Behavior | Exit code |\n|---|---|---|")
    write_dataset(tmp / "ok.csv", 20)
    cases: dict[str, Callable[[Path], Path]] = {
        "missing config.yaml": lambda d: d / "nope.yaml",
        "invalid YAML": lambda d: _write(d / "bad.yaml", "input: [unclosed"),
        "no `input` key": lambda d: _write(d / "c.yaml", "version: 1\noutput: {path: o.json}\n"),
        "low_stock_threshold = -1": lambda d: write_config(d, "ok.csv", threshold=-1),
        "input file is missing": lambda d: write_config(d, "absent.csv"),
        "output directory does not exist": lambda d: write_config(d, "ok.csv"),
    }
    for case, make in cases.items():
        case_dir = tmp / case.replace(" ", "_").replace("`", "")
        case_dir.mkdir()
        if case != "missing config.yaml":
            (case_dir / "ok.csv").write_text((tmp / "ok.csv").read_text())
        config_path = make(case_dir)
        try:
            load_config(config_path)
            behavior = "configuration accepted"
        except ConfigurationError as error:
            behavior = f"ConfigurationError: {error}".replace(str(case_dir), "").replace("|", "/")
        code = run_import(config_path)
        if code == 0 and case == "output directory does not exist":
            behavior += "; directory out/ created automatically"
        if code == 3:
            behavior = "InputFileError: input file not found"
        print(f"| {case} | {behavior[:110]} | {code} |")


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def main() -> None:
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        experiment_strict_vs_tolerant(tmp)
        experiment_streaming_vs_eager(tmp)
        experiment_chaining()
        experiment_atomic_output(tmp)
        experiment_config_errors(tmp)


if __name__ == "__main__":
    main()
