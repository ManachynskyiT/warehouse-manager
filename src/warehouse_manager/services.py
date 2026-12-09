"""Application/service layer. Services receive their dependencies via the constructor (DI)."""

import logging
from dataclasses import dataclass

from warehouse_manager.dto import StockReport
from warehouse_manager.exceptions import ReorderError
from warehouse_manager.models import (
    ReceiptOperation,
    StockOperation,
    Supplier,
    Warehouse,
    WarehouseItem,
    WriteOffOperation,
)
from warehouse_manager.protocols import LowStockRule, Notifier, ReorderPolicy, SupplierGateway
from warehouse_manager.repositories import AbstractRepository
from warehouse_manager.value_objects import Money

logger = logging.getLogger(__name__)

SORT_KEYS: tuple[str, ...] = ("code", "name", "quantity", "price", "value")


# --- Strategies (Open/Closed: a new rule is a new class, the service is not changed) ---


@dataclass(frozen=True)
class MinimumStockRule:
    """Low stock when quantity is below the item's own minimum_stock."""

    def is_low(self, item: WarehouseItem) -> bool:
        return item.is_low_stock


@dataclass(frozen=True)
class ThresholdRule:
    """Low stock when quantity is below a single global threshold."""

    threshold: int

    def is_low(self, item: WarehouseItem) -> bool:
        return item.quantity < self.threshold


@dataclass(frozen=True)
class RefillToLevelPolicy:
    """Order enough items to reach `target_level` (but at least `minimum_order`)."""

    target_level: int
    minimum_order: int = 1

    def quantity_to_order(self, item: WarehouseItem) -> int:
        return max(self.target_level - item.quantity, self.minimum_order)


class InventoryService:
    """Stock movements, search and valuation. Single responsibility: inventory state."""

    def __init__(
        self,
        repository: AbstractRepository[str, WarehouseItem],
        low_stock_rule: LowStockRule | None = None,
    ) -> None:
        self._repository = repository
        self._low_stock_rule: LowStockRule = low_stock_rule or MinimumStockRule()
        self.operations: list[StockOperation] = []

    def add_item(self, item: WarehouseItem) -> WarehouseItem:
        self._repository.add(item)
        return item

    def get(self, code: str) -> WarehouseItem:
        return self._repository.get(code.strip().upper())

    def find(self, code: str) -> WarehouseItem | None:
        return self._repository.find(code.strip().upper())

    def list_items(self) -> list[WarehouseItem]:
        return self._repository.list()

    def _apply(self, operation: StockOperation) -> StockOperation:
        operation.apply(self.get(operation.product_code))
        self.operations.append(operation)
        logger.info(
            "%s %s x%s", operation.operation_type, operation.product_code, operation.quantity
        )
        return operation

    def receive(self, code: str, quantity: int) -> ReceiptOperation:
        operation = ReceiptOperation(code.strip().upper(), quantity)
        self._apply(operation)
        return operation

    def write_off(self, code: str, quantity: int, reason: str = "write-off") -> WriteOffOperation:
        operation = WriteOffOperation(code.strip().upper(), quantity, reason=reason)
        self._apply(operation)
        return operation

    def total_value(self) -> Money:
        return sum((item.total_value for item in self._repository.list()), Money.zero())

    def low_stock_items(self) -> list[WarehouseItem]:
        return [item for item in self._repository.list() if self._low_stock_rule.is_low(item)]

    def search(
        self,
        name: str | None = None,
        category: str | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
    ) -> list[WarehouseItem]:
        """Search by several optional criteria at once."""
        result = []
        for item in self._repository.list():
            price = item.product.price.amount
            if name is not None and name.lower() not in item.product.name.lower():
                continue
            if category is not None and item.product.category != category:
                continue
            if min_price is not None and price < min_price:
                continue
            if max_price is not None and price > max_price:
                continue
            result.append(item)
        return result

    def sorted_items(self, key: str = "name", reverse: bool = False) -> list[WarehouseItem]:
        getters = {
            "code": lambda item: item.code,
            "name": lambda item: item.product.name.lower(),
            "quantity": lambda item: item.quantity,
            "price": lambda item: item.product.price.amount,
            "value": lambda item: item.total_value.amount,
        }
        if key not in getters:
            raise ValueError(f"Unknown sort key {key!r}; expected one of {SORT_KEYS}")
        return sorted(self._repository.list(), key=getters[key], reverse=reverse)

    def snapshot(self, name: str = "Main warehouse") -> Warehouse:
        return Warehouse(name, self._repository.list())


class ReorderService:
    """Orders low-stock products from a supplier. All collaborators are injected."""

    def __init__(
        self,
        inventory: InventoryService,
        gateway: SupplierGateway,
        notifier: Notifier,
        policy: ReorderPolicy,
        supplier: Supplier,
    ) -> None:
        self._inventory = inventory
        self._gateway = gateway
        self._notifier = notifier
        self._policy = policy
        self._supplier = supplier

    def reorder_low_stock(self) -> dict[str, str]:
        """Place an order for every low-stock item. Returns {product_code: order_id}."""
        orders: dict[str, str] = {}
        for item in self._inventory.low_stock_items():
            quantity = self._policy.quantity_to_order(item)
            try:
                order_id = self._gateway.place_order(self._supplier, item.code, quantity)
            except Exception as error:
                raise ReorderError(f"Could not reorder {item.code}") from error
            orders[item.code] = order_id
            self._notifier.notify(f"Ordered {quantity} x {item.code}: {order_id}")
        return orders


class ReportService:
    """Builds reports from the current state of the inventory."""

    def __init__(self, inventory: InventoryService) -> None:
        self._inventory = inventory

    def build_report(self, warehouse_name: str = "Main warehouse") -> StockReport:
        warehouse = self._inventory.snapshot(warehouse_name)
        total = warehouse.total_value()
        return {
            "warehouse": warehouse.name,
            "positions": len(warehouse),
            "total_quantity": sum(item.quantity for item in warehouse),
            "total_value": total.amount,
            "currency": total.currency,
            "low_stock": [item.code for item in self._inventory.low_stock_items()],
        }


def classify_stock_level(quantity: int, minimum_stock: int) -> str:
    """Stock level of a position: "out-of-stock", "low" or "ok"."""
    if quantity == 0:
        return "out-of-stock"
    if quantity < minimum_stock:
        return "low"
    return "ok"
