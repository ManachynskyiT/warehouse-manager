"""Custom exceptions of the warehouse domain."""


class WarehouseError(Exception):
    """Base class for all warehouse errors."""


class InvalidQuantityError(WarehouseError):
    """Raised when a stock movement quantity is not a positive integer."""

    def __init__(self, quantity: int) -> None:
        self.quantity = quantity
        super().__init__(f"Quantity must be a positive integer, got {quantity}")


class InsufficientStockError(WarehouseError):
    """Raised when a write-off requests more items than are in stock."""

    def __init__(self, code: str, requested: int, available: int) -> None:
        self.code = code
        self.requested = requested
        self.available = available
        super().__init__(
            f"Cannot write off {requested} item(s) of {code}: only {available} in stock"
        )


class ProductNotFoundError(WarehouseError):
    """Raised when a product with the given code does not exist."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Product {code!r} not found")
