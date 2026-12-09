"""Custom exception hierarchy of the warehouse domain.

WarehouseError
├── DomainValidationError
├── InvalidQuantityError
├── InsufficientStockError
├── ProductNotFoundError
├── DuplicateProductError
└── ReorderError
"""


class WarehouseError(Exception):
    """Base class for all warehouse errors."""


class DomainValidationError(WarehouseError):
    """Raised when a domain object receives invalid data."""


class InvalidQuantityError(WarehouseError):
    """Raised when a stock movement quantity is not a positive integer."""

    def __init__(self, quantity: object) -> None:
        self.quantity = quantity
        super().__init__(f"Quantity must be a positive integer, got {quantity!r}")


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


class DuplicateProductError(WarehouseError):
    """Raised when a product with the same code is added twice."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Product {code!r} already exists")


class ReorderError(WarehouseError):
    """Raised when an order to a supplier cannot be placed."""
