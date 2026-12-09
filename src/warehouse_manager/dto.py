"""TypedDict payloads for data that crosses the boundary of the domain (files, API)."""

from typing import NotRequired, TypedDict

from warehouse_manager.models import Product, WarehouseItem
from warehouse_manager.value_objects import Money, ProductCode


class ProductPayload(TypedDict):
    """External (dict) representation of a stock position. It is NOT a domain entity."""

    code: str
    name: str
    quantity: int
    price: float
    category: NotRequired[str]
    minimum_stock: NotRequired[int]


class StockReport(TypedDict):
    warehouse: str
    positions: int
    total_quantity: int
    total_value: float
    currency: str
    low_stock: list[str]


def item_from_payload(payload: ProductPayload) -> WarehouseItem:
    """Convert an external payload into a validated domain object."""
    product = Product(
        code=ProductCode(payload["code"]),
        name=payload["name"],
        price=Money(payload["price"]),
        category=payload.get("category", "general"),
    )
    return WarehouseItem(
        product=product,
        quantity=payload["quantity"],
        minimum_stock=payload.get("minimum_stock", 5),
    )


def item_to_payload(item: WarehouseItem) -> ProductPayload:
    return {
        "code": item.code,
        "name": item.product.name,
        "quantity": item.quantity,
        "price": item.product.price.amount,
        "category": item.product.category,
        "minimum_stock": item.minimum_stock,
    }
