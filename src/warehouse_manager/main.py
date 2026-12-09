"""Application entry point: demo scenario and interactive console menu."""

import argparse
from collections.abc import Callable, Sequence

from warehouse_manager.constants import CURRENCY, LOW_STOCK_THRESHOLD
from warehouse_manager.exceptions import WarehouseError
from warehouse_manager.models import Product
from warehouse_manager.services import (
    SORT_KEYS,
    calculate_statistics,
    calculate_total_value,
    find_low_stock,
    find_product,
    get_product,
    receive_stock,
    search_products,
    sort_products,
    write_off_stock,
)


def create_demo_products() -> list[Product]:
    return [
        Product(code="P-001", name="Laptop Lenovo IdeaPad", quantity=12, price=28500.0),
        Product(code="P-002", name="Wireless mouse", quantity=3, price=650.0),
        Product(code="P-003", name="USB-C cable", quantity=40, price=199.0),
        Product(code="P-004", name="Monitor 27 inch", quantity=4, price=9800.0),
        Product(code="P-005", name="Mechanical keyboard", quantity=15, price=2400.0),
    ]


def print_products(products: list[Product]) -> None:
    if not products:
        print("  (no products)")
        return
    print(f"  {'Code':8}{'Name':26}{'Qty':>6}{'Price':>12}{'Value':>14}")
    for product in products:
        print(
            f"  {product.code:8}{product.name:26}{product.quantity:>6}"
            f"{product.price:>12.2f}{product.total_value:>14.2f}"
        )


def print_statistics(products: list[Product]) -> None:
    stats = calculate_statistics(products)
    print(f"  Positions:      {stats['positions']}")
    print(f"  Total quantity: {stats['total_quantity']}")
    print(f"  Total value:    {stats['total_value']:.2f} {CURRENCY}")
    print(f"  Average price:  {stats['average_price']:.2f} {CURRENCY}")


def run_demo() -> None:
    products = create_demo_products()

    print("\nWarehouse:")
    print_products(products)

    print(f"\nTotal warehouse value: {calculate_total_value(products):.2f} {CURRENCY}")

    print("\nReceipt: +10 x P-002")
    receive_stock(get_product(products, "P-002"), 10)

    print("Write-off: -5 x P-001")
    write_off_stock(get_product(products, "P-001"), 5)

    print("Write-off: -100 x P-004 (must be rejected)")
    try:
        write_off_stock(get_product(products, "P-004"), 100)
    except WarehouseError as error:
        print(f"  Error: {error}")

    print("\nWarehouse after movements:")
    print_products(products)

    print(f"\nLow stock (quantity < {LOW_STOCK_THRESHOLD}):")
    print_products(find_low_stock(products))

    found = find_product(products, "p-003")
    if found is not None:
        print(f"\nProduct found by code: {found.code} {found.name}, qty={found.quantity}")

    print("\nSorted by value (descending):")
    print_products(sort_products(products, key="value", reverse=True))

    print("\nSearch: price 500..10000 and quantity <= 20:")
    print_products(search_products(products, min_price=500, max_price=10000, max_quantity=20))

    print("\nStatistics:")
    print_statistics(products)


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
    print("8. Statistics")
    print("0. Exit")


def _add_product(products: list[Product]) -> None:
    code = read_text("Code: ").upper()
    if find_product(products, code) is not None:
        print(f"Product {code} already exists.")
        return
    name = read_text("Name: ")
    quantity = read_int("Quantity: ", minimum=0)
    price = read_float("Price: ")
    products.append(Product(code=code, name=name, quantity=quantity, price=price))
    print("Product added.")


def _move_stock(products: list[Product], incoming: bool) -> None:
    product = get_product(products, read_text("Code: "))
    quantity = read_int("Quantity: ")
    if incoming:
        receive_stock(product, quantity)
    else:
        write_off_stock(product, quantity)
    print(f"Done. {product.code} quantity is now {product.quantity}.")


def _sort(products: list[Product]) -> None:
    key = read_text(f"Sort by {'/'.join(SORT_KEYS)}: ").lower()
    print_products(sort_products(products, key=key))


def run_menu(products: list[Product]) -> None:
    actions: dict[str, Callable[[], None]] = {
        "1": lambda: print_products(products),
        "2": lambda: print_products([get_product(products, read_text("Code: "))]),
        "3": lambda: _add_product(products),
        "4": lambda: _move_stock(products, incoming=True),
        "5": lambda: _move_stock(products, incoming=False),
        "6": lambda: print_products(find_low_stock(products)),
        "7": lambda: _sort(products),
        "8": lambda: print_statistics(products),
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


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="warehouse-manager",
        description="Warehouse stock management",
    )
    parser.add_argument(
        "--menu",
        action="store_true",
        help="start the interactive console menu instead of the demo",
    )
    args = parser.parse_args(argv)
    if args.menu:
        run_menu(create_demo_products())
    else:
        run_demo()


if __name__ == "__main__":
    main()
