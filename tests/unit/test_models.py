"""Unit tests of the domain model: value objects, Product, WarehouseItem, Warehouse."""

import pytest

from tests.conftest import ItemFactory
from warehouse_manager.exceptions import (
    DomainValidationError,
    DuplicateProductError,
    InsufficientStockError,
    InvalidQuantityError,
    ProductNotFoundError,
)
from warehouse_manager.models import (
    Product,
    ReceiptOperation,
    Warehouse,
    WarehouseItem,
    WriteOffOperation,
)
from warehouse_manager.value_objects import Money, ProductCode


def test_money_addition_and_multiplication() -> None:
    assert Money(10.25) + Money(4.75) == Money(15.0)
    assert (Money(19.99) * 3).amount == pytest.approx(59.97)


def test_money_is_immutable() -> None:
    money = Money(10)
    with pytest.raises(AttributeError):
        money.amount = 20  # type: ignore[misc]


def test_money_comparison_uses_total_ordering() -> None:
    assert Money(5) < Money(7) <= Money(7) < Money(8)


def test_negative_money_is_rejected() -> None:
    with pytest.raises(DomainValidationError, match="must be >= 0"):
        Money(-0.01)


def test_money_with_different_currencies_cannot_be_added() -> None:
    with pytest.raises(DomainValidationError, match="Currency mismatch"):
        Money(1, "UAH") + Money(1, "USD")


@pytest.mark.parametrize("raw, expected", [("p-001", "P-001"), (" ab-1234 ", "AB-1234")])
def test_product_code_is_normalized(raw: str, expected: str) -> None:
    assert ProductCode(raw).value == expected


@pytest.mark.parametrize("raw", ["", "001", "P001", "P-1", "TOOLONG-123"])
def test_invalid_product_code_is_rejected(raw: str) -> None:
    with pytest.raises(DomainValidationError):
        ProductCode(raw)


def test_product_with_empty_name_is_rejected() -> None:
    with pytest.raises(DomainValidationError, match="name"):
        Product(ProductCode("P-001"), "   ", Money(10))


def test_item_total_value(make_item: ItemFactory) -> None:
    item = make_item(price=19.99, quantity=3)
    assert item.total_value.amount == pytest.approx(59.97)


def test_receive_increases_quantity(make_item: ItemFactory) -> None:
    item = make_item(quantity=10)
    item.receive(5)
    assert item.quantity == 15


def test_write_off_decreases_quantity(make_item: ItemFactory) -> None:
    item = make_item(quantity=10)
    item.write_off(10)  # boundary: the whole stock
    assert item.quantity == 0


def test_write_off_more_than_stock_raises_and_keeps_quantity(make_item: ItemFactory) -> None:
    item = make_item(code="P-007", quantity=3)
    with pytest.raises(InsufficientStockError) as error_info:
        item.write_off(4)
    error = error_info.value
    assert (error.code, error.requested, error.available) == ("P-007", 4, 3)
    assert item.quantity == 3


@pytest.mark.parametrize("quantity", [0, -1, 2.5, "3", True])
def test_invalid_movement_quantity_is_rejected(make_item: ItemFactory, quantity: object) -> None:
    item = make_item(quantity=10)
    with pytest.raises(InvalidQuantityError):
        item.receive(quantity)  # type: ignore[arg-type]
    assert item.quantity == 10


def test_negative_stock_cannot_be_created(make_item: ItemFactory) -> None:
    with pytest.raises(DomainValidationError):
        make_item(quantity=-1)


@pytest.mark.parametrize(
    "quantity, minimum_stock, expected",
    [(4, 5, True), (5, 5, False), (0, 0, False), (0, 1, True)],
)
def test_low_stock_boundaries(
    make_item: ItemFactory, quantity: int, minimum_stock: int, expected: bool
) -> None:
    assert make_item(quantity=quantity, minimum_stock=minimum_stock).is_low_stock is expected


def test_stock_operations_apply_and_sign(make_item: ItemFactory) -> None:
    item = make_item(quantity=10)
    receipt = ReceiptOperation("P-001", 5)
    write_off = WriteOffOperation("P-001", 3)
    receipt.apply(item)
    write_off.apply(item)
    assert item.quantity == 12
    assert (receipt.signed_quantity, write_off.signed_quantity) == (5, -3)


def test_warehouse_collection_protocol(make_item: ItemFactory) -> None:
    first, second = (
        make_item("P-001", price=10, quantity=2),
        make_item("P-002", price=5, quantity=4),
    )
    warehouse = Warehouse("Main", [first, second])
    assert len(warehouse) == 2
    assert "p-002" in warehouse
    assert warehouse["P-001"] is first
    assert list(warehouse) == [first, second]
    assert warehouse.total_value() == Money(40)


def test_warehouse_rejects_duplicates_and_unknown_codes(make_item: ItemFactory) -> None:
    warehouse = Warehouse("Main", [make_item("P-001")])
    with pytest.raises(DuplicateProductError):
        warehouse.add(make_item("P-001"))
    with pytest.raises(ProductNotFoundError):
        warehouse["P-999"]


def test_item_can_be_created_from_parts() -> None:
    item = WarehouseItem(Product(ProductCode("P-010"), "Desk", Money(7200)), quantity=5)
    assert str(item) == "P-010 Desk x5 (36000.00 UAH)"
