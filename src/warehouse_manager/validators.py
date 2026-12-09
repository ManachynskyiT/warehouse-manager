"""Validation of raw input records and conversion into domain objects."""

from collections.abc import Collection
from typing import Any

from warehouse_manager.exceptions import DomainValidationError, RecordValidationError
from warehouse_manager.models import Product, WarehouseItem
from warehouse_manager.value_objects import Money, ProductCode


def _text(row: dict[str, Any], field: str) -> str:
    value = row.get(field)
    return "" if value is None else str(value).strip()


def parse_record(
    line_number: int,
    row: dict[str, Any],
    allowed_categories: Collection[str] = (),
) -> WarehouseItem:
    """Validate one record. The original cause is kept via exception chaining (`from`)."""
    if "_error" in row:
        raise RecordValidationError(line_number, str(row["_error"]), row)
    code = _text(row, "code")
    name = _text(row, "name")
    category = _text(row, "category") or "general"
    if not code:
        raise RecordValidationError(line_number, "code is empty", row)
    if not name:
        raise RecordValidationError(line_number, "name is empty", row)
    try:
        quantity = int(_text(row, "quantity"))
    except ValueError as error:
        raise RecordValidationError(
            line_number, f"quantity is not an integer: {row.get('quantity')!r}", row
        ) from error
    try:
        price = float(_text(row, "price"))
    except ValueError as error:
        raise RecordValidationError(
            line_number, f"price is not a number: {row.get('price')!r}", row
        ) from error
    if quantity < 0:
        raise RecordValidationError(line_number, f"quantity must be >= 0, got {quantity}", row)
    if price < 0:
        raise RecordValidationError(line_number, f"price must be >= 0, got {price}", row)
    if allowed_categories and category not in allowed_categories:
        raise RecordValidationError(line_number, f"unknown category {category!r}", row)
    try:
        product = Product(ProductCode(code), name, Money(price), category)
        return WarehouseItem(product, quantity)
    except DomainValidationError as error:
        raise RecordValidationError(line_number, str(error), row) from error
