"""Manual dependency injection container: the only place where concrete classes are chosen."""

from dataclasses import dataclass

from warehouse_manager.adapters import ConsoleNotifier, DemoSupplierGateway
from warehouse_manager.models import Product, Supplier, WarehouseItem
from warehouse_manager.protocols import Notifier, SupplierGateway
from warehouse_manager.repositories import InMemoryWarehouseRepository
from warehouse_manager.services import (
    InventoryService,
    RefillToLevelPolicy,
    ReorderService,
    ReportService,
)
from warehouse_manager.value_objects import Money, ProductCode

DEFAULT_SUPPLIER = Supplier(name="TechSupply LLC", email="orders@techsupply.example")


@dataclass
class Container:
    inventory: InventoryService
    reorder: ReorderService
    reports: ReportService


def demo_items() -> list[WarehouseItem]:
    rows = [
        ("P-001", "Laptop Lenovo IdeaPad", 28500.0, "electronics", 12),
        ("P-002", "Wireless mouse", 650.0, "accessories", 3),
        ("P-003", "USB-C cable", 199.0, "accessories", 40),
        ("P-004", "Monitor 27 inch", 9800.0, "electronics", 4),
        ("P-005", "Mechanical keyboard", 2400.0, "accessories", 15),
    ]
    return [
        WarehouseItem(Product(ProductCode(code), name, Money(price), category), quantity)
        for code, name, price, category, quantity in rows
    ]


def build_container(
    gateway: SupplierGateway | None = None,
    notifier: Notifier | None = None,
    items: list[WarehouseItem] | None = None,
) -> Container:
    inventory = InventoryService(InMemoryWarehouseRepository())
    for item in demo_items() if items is None else items:
        inventory.add_item(item)
    reorder = ReorderService(
        inventory=inventory,
        gateway=gateway or DemoSupplierGateway(),
        notifier=notifier or ConsoleNotifier(),
        policy=RefillToLevelPolicy(target_level=20),
        supplier=DEFAULT_SUPPLIER,
    )
    return Container(inventory=inventory, reorder=reorder, reports=ReportService(inventory))
