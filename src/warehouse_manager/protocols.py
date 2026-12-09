"""Small interfaces (Interface Segregation Principle) used for dependency injection."""

from typing import Protocol, runtime_checkable

from warehouse_manager.models import Supplier, WarehouseItem


class LowStockRule(Protocol):
    """Strategy that decides whether a position is low on stock."""

    def is_low(self, item: WarehouseItem) -> bool: ...


class ReorderPolicy(Protocol):
    """Strategy that decides how many items to order for a low-stock position."""

    def quantity_to_order(self, item: WarehouseItem) -> int: ...


@runtime_checkable
class SupplierGateway(Protocol):
    """External system that accepts purchase orders. Returns an order id."""

    def place_order(self, supplier: Supplier, product_code: str, quantity: int) -> str: ...


@runtime_checkable
class Notifier(Protocol):
    def notify(self, message: str) -> None: ...
