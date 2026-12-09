"""Shared fixtures of the test suite."""

from collections.abc import Callable
from pathlib import Path

import pytest

from warehouse_manager.models import Product, WarehouseItem
from warehouse_manager.repositories import InMemoryWarehouseRepository
from warehouse_manager.services import InventoryService
from warehouse_manager.value_objects import Money, ProductCode

ItemFactory = Callable[..., WarehouseItem]

STOCK_CSV = """code,name,quantity,price,category
P-001,Laptop,12,28500.00,electronics
P-002,Wireless mouse,3,650.00,accessories
P-003,USB-C cable,40,199.00,accessories
P-004,Printer,wrong,8700.00,electronics
P-005,Monitor,4,9800.00,electronics
"""


@pytest.fixture
def make_item() -> ItemFactory:
    """Fixture factory: builds a WarehouseItem with sensible defaults."""

    def factory(
        code: str = "P-001",
        name: str = "Laptop",
        price: float = 100.0,
        quantity: int = 10,
        minimum_stock: int = 5,
        category: str = "electronics",
    ) -> WarehouseItem:
        product = Product(ProductCode(code), name, Money(price), category)
        return WarehouseItem(product, quantity, minimum_stock)

    return factory


@pytest.fixture
def inventory(make_item: ItemFactory) -> InventoryService:
    """Inventory with three positions; P-002 is low on stock (3 < 5)."""
    service = InventoryService(InMemoryWarehouseRepository())
    service.add_item(make_item("P-001", "Laptop", 28500.0, 12))
    service.add_item(make_item("P-002", "Wireless mouse", 650.0, 3, category="accessories"))
    service.add_item(make_item("P-003", "USB-C cable", 199.0, 40, category="accessories"))
    return service


@pytest.fixture
def stock_csv(tmp_path: Path) -> Path:
    path = tmp_path / "stock.csv"
    path.write_text(STOCK_CSV, encoding="utf-8")
    return path


@pytest.fixture
def config_file(tmp_path: Path, stock_csv: Path) -> Callable[..., Path]:
    """Returns a function that writes config.yaml into tmp_path with given options."""

    def write(skip_invalid: bool = True, threshold: int = 5) -> Path:
        path = tmp_path / "config.yaml"
        path.write_text(
            f"""
version: 1
input:
  path: {stock_csv.name}
output:
  path: output/stock.json
  low_stock_path: output/low_stock.json
  errors_path: output/errors.csv
processing:
  skip_invalid: {str(skip_invalid).lower()}
  low_stock_threshold: {threshold}
  allowed_categories: [electronics, accessories]
logging:
  level: WARNING
""",
            encoding="utf-8",
        )
        return path

    return write
