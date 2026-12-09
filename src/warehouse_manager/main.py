"""Application entry point: demo scenario and interactive console menu."""

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from warehouse_manager.bootstrap import Container, build_container
from warehouse_manager.config import load_config
from warehouse_manager.database import get_database_url
from warehouse_manager.db_demo import run_db_demo
from warehouse_manager.exceptions import (
    ConfigurationError,
    ExportError,
    InputFileError,
    RecordValidationError,
    WarehouseError,
)
from warehouse_manager.import_service import StockImporter
from warehouse_manager.logging_config import configure_logging
from warehouse_manager.models import Product, WarehouseItem
from warehouse_manager.reporting import (
    ComposedReportWriter,
    CsvReportWriter,
    MarkdownReportWriter,
    MarkdownRowFormatter,
)
from warehouse_manager.services import SORT_KEYS, InventoryService
from warehouse_manager.value_objects import Money, ProductCode


def print_items(items: list[WarehouseItem]) -> None:
    if not items:
        print("  (no products)")
        return
    print(f"  {'Code':8}{'Name':26}{'Qty':>6}{'Price':>12}{'Value':>14}")
    for item in items:
        print(
            f"  {item.code:8}{item.product.name:26}{item.quantity:>6}"
            f"{item.product.price.amount:>12.2f}{item.total_value.amount:>14.2f}"
        )


def run_demo(container: Container) -> None:
    inventory = container.inventory

    print("\nWarehouse:")
    print_items(inventory.list_items())
    print(f"\nTotal warehouse value: {inventory.total_value()}")

    print("\nReceipt: +10 x P-002")
    inventory.receive("P-002", 10)
    print("Write-off: -5 x P-001")
    inventory.write_off("P-001", 5)
    print("Write-off: -100 x P-004 (must be rejected)")
    try:
        inventory.write_off("P-004", 100)
    except WarehouseError as error:
        print(f"  Error: {error}")

    print("\nWarehouse after movements:")
    print_items(inventory.list_items())

    print("\nLow stock:")
    print_items(inventory.low_stock_items())

    found = inventory.find("p-003")
    if found is not None:
        print(f"\nProduct found by code: {found}")

    print("\nSorted by value (descending):")
    print_items(inventory.sorted_items(key="value", reverse=True))

    print("\nSearch: category=accessories, price 500..10000:")
    print_items(inventory.search(category="accessories", min_price=500, max_price=10000))

    print("\nReorder low-stock positions (dependency injection):")
    orders = container.reorder.reorder_low_stock()
    print(f"  orders: {orders}")

    print("\nReport (TypedDict):")
    print(json.dumps(container.reports.build_report(), indent=2))

    warehouse = inventory.snapshot()
    print(f"\n{warehouse!r}; 'P-001' in warehouse -> {'P-001' in warehouse}")
    print("\nInheritance (CsvReportWriter):")
    print(CsvReportWriter().render(list(warehouse)[:2]))
    print("\nInheritance (MarkdownReportWriter):")
    print(MarkdownReportWriter().render(list(warehouse)[:2]))
    print("\nComposition (ComposedReportWriter + MarkdownRowFormatter):")
    print(ComposedReportWriter(MarkdownRowFormatter()).render(list(warehouse)[:2]))


def read_text(prompt: str) -> str:
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("Value must not be empty.")


def read_int(prompt: str, minimum: int = 1) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("Please enter an integer.")
            continue
        if value < minimum:
            print(f"Value must be >= {minimum}.")
            continue
        return value


def read_float(prompt: str, minimum: float = 0.0) -> float:
    while True:
        raw = input(prompt).strip().replace(",", ".")
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if value < minimum:
            print(f"Value must be >= {minimum}.")
            continue
        return value


def print_menu() -> None:
    print()
    print("1. Show all products")
    print("2. Find product by code")
    print("3. Add product")
    print("4. Receipt (incoming goods)")
    print("5. Write-off")
    print("6. Low-stock products")
    print("7. Sort products")
    print("8. Total warehouse value")
    print("0. Exit")


def _add_product(inventory: InventoryService) -> None:
    code = ProductCode(read_text("Code (e.g. P-010): "))
    product = Product(code, read_text("Name: "), Money(read_float("Price: ")))
    inventory.add_item(WarehouseItem(product, read_int("Quantity: ", minimum=0)))
    print("Product added.")


def _move_stock(inventory: InventoryService, incoming: bool) -> None:
    code = read_text("Code: ")
    quantity = read_int("Quantity: ")
    if incoming:
        inventory.receive(code, quantity)
    else:
        inventory.write_off(code, quantity)
    print(f"Done. {code.upper()} quantity is now {inventory.get(code).quantity}.")


def run_menu(inventory: InventoryService) -> None:
    actions: dict[str, Callable[[], None]] = {
        "1": lambda: print_items(inventory.list_items()),
        "2": lambda: print_items([inventory.get(read_text("Code: "))]),
        "3": lambda: _add_product(inventory),
        "4": lambda: _move_stock(inventory, incoming=True),
        "5": lambda: _move_stock(inventory, incoming=False),
        "6": lambda: print_items(inventory.low_stock_items()),
        "7": lambda: print_items(
            inventory.sorted_items(key=read_text(f"Sort by {'/'.join(SORT_KEYS)}: ").lower())
        ),
        "8": lambda: print(f"Total value: {inventory.total_value()}"),
    }
    while True:
        print_menu()
        command = input("Select command: ").strip()
        if command == "0":
            print("Goodbye.")
            return
        action = actions.get(command)
        if action is None:
            print("Unknown command.")
            continue
        try:
            action()
        except (WarehouseError, ValueError) as error:
            print(f"Error: {error}")


EXIT_OK = 0
EXIT_CONFIG_ERROR = 2
EXIT_INPUT_ERROR = 3
EXIT_INVALID_DATA = 4
EXIT_EXPORT_ERROR = 5


def run_import(config_path: Path, strict: bool | None = None) -> int:
    """Import stock data according to config.yaml. Returns a process exit code."""
    try:
        config = load_config(config_path)
    except ConfigurationError as error:
        logging.basicConfig(level="ERROR")
        logging.getLogger(__name__).error("configuration error: %s", error)
        return EXIT_CONFIG_ERROR
    if strict is not None:
        processing = replace(config.processing, skip_invalid=not strict)
        config = replace(config, processing=processing)
    configure_logging(config.logging.level, config.logging.file)
    log = logging.getLogger(__name__)
    importer = StockImporter(config)
    try:
        stats = importer.run()
    except RecordValidationError as error:
        log.critical("import aborted in strict mode: %s", error)
        return EXIT_INVALID_DATA
    except InputFileError as error:
        log.critical("input error: %s", error)
        return EXIT_INPUT_ERROR
    except ExportError as error:
        log.critical("export error: %s (cause: %r)", error, error.__cause__)
        return EXIT_EXPORT_ERROR
    print(json.dumps(stats.as_dict(), indent=2))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="warehouse-manager",
        description="Warehouse stock management",
    )
    parser.add_argument("--menu", action="store_true", help="same as the `menu` command")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("demo", help="run the demonstration scenario (default)")
    commands.add_parser("menu", help="interactive console menu")
    db_parser = commands.add_parser("db-demo", help="database demo (SQLite + SQLAlchemy)")
    db_parser.add_argument("--database-url", default=None, help="default: $DATABASE_URL")
    serve_parser = commands.add_parser("serve", help="run the REST API with uvicorn")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    import_parser = commands.add_parser("import", help="import stock data (config.yaml)")
    import_parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    mode = import_parser.add_mutually_exclusive_group()
    mode.add_argument("--strict", dest="strict", action="store_true", default=None)
    mode.add_argument("--tolerant", dest="strict", action="store_false")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "import":
        return run_import(args.config, args.strict)
    if args.command == "db-demo":
        run_db_demo(args.database_url or get_database_url())
        return EXIT_OK
    if args.command == "serve":  # pragma: no cover - starts a blocking server
        import uvicorn

        uvicorn.run("warehouse_manager.api:app", host=args.host, port=args.port)
        return EXIT_OK
    container = build_container()
    if args.menu or args.command == "menu":
        run_menu(container.inventory)
    else:
        run_demo(container)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
