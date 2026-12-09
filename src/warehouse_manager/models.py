"""Data models of the warehouse."""

from dataclasses import dataclass

from warehouse_manager.constants import LOW_STOCK_THRESHOLD


@dataclass
class Product:
    """A stock position: product code, name, quantity in stock and unit price."""

    code: str
    name: str
    quantity: int
    price: float

    @property
    def total_value(self) -> float:
        """Value of all items of this product in stock."""
        return self.quantity * self.price

    def is_low_stock(self, threshold: int = LOW_STOCK_THRESHOLD) -> bool:
        """Return True when the quantity is below the low-stock threshold."""
        return self.quantity < threshold
