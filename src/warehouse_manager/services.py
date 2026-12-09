"""Business logic of the warehouse: stock movements, search and statistics."""

from warehouse_manager.constants import LOW_STOCK_THRESHOLD
from warehouse_manager.exceptions import (
    InsufficientStockError,
    InvalidQuantityError,
    ProductNotFoundError,
)
from warehouse_manager.models import Product

SORT_KEYS: tuple[str, ...] = ("code", "name", "quantity", "price", "value")


def _validate_quantity(quantity: int) -> None:
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise InvalidQuantityError(quantity)


def receive_stock(product: Product, quantity: int) -> Product:
    """Register incoming goods (receipt) and return the updated product."""
    _validate_quantity(quantity)
    product.quantity += quantity
    return product


def write_off_stock(product: Product, quantity: int) -> Product:
    """Write off goods from stock. Stock can never become negative."""
    _validate_quantity(quantity)
    if quantity > product.quantity:
        raise InsufficientStockError(product.code, quantity, product.quantity)
    product.quantity -= quantity
    return product


def find_product(products: list[Product], code: str) -> Product | None:
    """Find a product by its code (case-insensitive)."""
    wanted = code.strip().upper()
    for product in products:
        if product.code.upper() == wanted:
            return product
    return None


def get_product(products: list[Product], code: str) -> Product:
    """Same as find_product(), but raises ProductNotFoundError when absent."""
    product = find_product(products, code)
    if product is None:
        raise ProductNotFoundError(code)
    return product


def search_products(
    products: list[Product],
    name: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    max_quantity: int | None = None,
) -> list[Product]:
    """Search products by several optional criteria at once."""
    result: list[Product] = []
    for product in products:
        if name is not None and name.lower() not in product.name.lower():
            continue
        if min_price is not None and product.price < min_price:
            continue
        if max_price is not None and product.price > max_price:
            continue
        if max_quantity is not None and product.quantity > max_quantity:
            continue
        result.append(product)
    return result


def calculate_total_value(products: list[Product]) -> float:
    """Total value of the warehouse: sum of quantity * price."""
    return sum(product.total_value for product in products)


def find_low_stock(
    products: list[Product],
    threshold: int = LOW_STOCK_THRESHOLD,
) -> list[Product]:
    """Products whose quantity is below the threshold."""
    return [product for product in products if product.is_low_stock(threshold)]


def sort_products(
    products: list[Product],
    key: str = "name",
    reverse: bool = False,
) -> list[Product]:
    """Return a new list sorted by one of SORT_KEYS."""
    if key not in SORT_KEYS:
        raise ValueError(f"Unknown sort key {key!r}; expected one of {SORT_KEYS}")
    if key == "value":
        return sorted(products, key=lambda product: product.total_value, reverse=reverse)
    return sorted(products, key=lambda product: getattr(product, key), reverse=reverse)


def calculate_statistics(products: list[Product]) -> dict[str, float]:
    """Basic statistics of the warehouse."""
    if not products:
        return {
            "positions": 0,
            "total_quantity": 0,
            "total_value": 0.0,
            "average_price": 0.0,
        }
    return {
        "positions": len(products),
        "total_quantity": sum(product.quantity for product in products),
        "total_value": calculate_total_value(products),
        "average_price": sum(product.price for product in products) / len(products),
    }
