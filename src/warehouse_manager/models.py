"""Domain model of the warehouse.

Product          — catalog data of a product (code, name, price, category)
WarehouseItem    — stock position: Product + quantity          (composition: has a Product)
Warehouse        — container of WarehouseItem objects            (custom collection class)
Supplier         — immutable supplier data
StockOperation   — abstract stock movement (ABC)
  ├── ReceiptOperation   — incoming goods                         (inheritance)
  └── WriteOffOperation  — goods written off
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import ClassVar

from warehouse_manager.constants import LOW_STOCK_THRESHOLD
from warehouse_manager.exceptions import (
    DomainValidationError,
    DuplicateProductError,
    InsufficientStockError,
    InvalidQuantityError,
    ProductNotFoundError,
)
from warehouse_manager.value_objects import Money, ProductCode


def validate_quantity(quantity: int) -> int:
    """A stock movement quantity must be a positive integer (bool is rejected)."""
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise InvalidQuantityError(quantity)
    return quantity


@dataclass
class Product:
    code: ProductCode
    name: str
    price: Money
    category: str = "general"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise DomainValidationError("Product name must not be empty")


@dataclass
class WarehouseItem:
    """A stock position. Has a Product (composition) and its quantity in stock."""

    product: Product
    quantity: int = 0
    minimum_stock: int = LOW_STOCK_THRESHOLD

    def __post_init__(self) -> None:
        if self.quantity < 0:
            raise DomainValidationError("Quantity in stock cannot be negative")
        if self.minimum_stock < 0:
            raise DomainValidationError("Minimum stock cannot be negative")

    @property
    def code(self) -> str:
        return self.product.code.value

    @property
    def total_value(self) -> Money:
        return self.product.price * self.quantity

    @property
    def is_low_stock(self) -> bool:
        return self.quantity < self.minimum_stock

    def receive(self, quantity: int) -> None:
        self.quantity += validate_quantity(quantity)

    def write_off(self, quantity: int) -> None:
        validate_quantity(quantity)
        if quantity > self.quantity:
            raise InsufficientStockError(self.code, quantity, self.quantity)
        self.quantity -= quantity

    def __str__(self) -> str:
        return f"{self.code} {self.product.name} x{self.quantity} ({self.total_value})"


class Warehouse:
    """Custom collection of stock positions with dict-like access by product code."""

    def __init__(self, name: str, items: list[WarehouseItem] | None = None) -> None:
        self.name = name
        self._items: dict[str, WarehouseItem] = {}
        for item in items or []:
            self.add(item)

    def add(self, item: WarehouseItem) -> None:
        if item.code in self._items:
            raise DuplicateProductError(item.code)
        self._items[item.code] = item

    def __getitem__(self, code: str) -> WarehouseItem:
        try:
            return self._items[code.strip().upper()]
        except KeyError:
            raise ProductNotFoundError(code) from None

    def __contains__(self, code: object) -> bool:
        return isinstance(code, str) and code.strip().upper() in self._items

    def __iter__(self) -> Iterator[WarehouseItem]:
        return iter(self._items.values())

    def __len__(self) -> int:
        return len(self._items)

    def __repr__(self) -> str:
        return f"Warehouse(name={self.name!r}, positions={len(self)})"

    def total_value(self) -> Money:
        return sum((item.total_value for item in self), Money.zero())


@dataclass(frozen=True)
class Supplier:
    name: str
    email: str
    lead_time_days: int = 3


@dataclass
class StockOperation(ABC):
    """Abstract stock movement. Subclasses define how it changes a WarehouseItem."""

    operation_type: ClassVar[str] = "operation"

    product_code: str
    quantity: int
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        validate_quantity(self.quantity)

    @abstractmethod
    def apply(self, item: WarehouseItem) -> None:
        """Change the stock of the item."""

    @property
    @abstractmethod
    def signed_quantity(self) -> int:
        """+quantity for incoming goods, -quantity for outgoing goods."""


@dataclass
class ReceiptOperation(StockOperation):
    operation_type: ClassVar[str] = "incoming"

    def apply(self, item: WarehouseItem) -> None:
        item.receive(self.quantity)

    @property
    def signed_quantity(self) -> int:
        return self.quantity


@dataclass
class WriteOffOperation(StockOperation):
    operation_type: ClassVar[str] = "write-off"

    reason: str = "write-off"

    def apply(self, item: WarehouseItem) -> None:
        item.write_off(self.quantity)

    @property
    def signed_quantity(self) -> int:
        return -self.quantity
