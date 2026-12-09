"""Unit tests of the service layer, including test doubles (Mock and fake repository)."""

from unittest.mock import Mock, call

import pytest

from tests.conftest import ItemFactory
from warehouse_manager.adapters import DemoSupplierGateway, MemoryNotifier
from warehouse_manager.exceptions import (
    DuplicateProductError,
    InsufficientStockError,
    ProductNotFoundError,
    ReorderError,
)
from warehouse_manager.models import Supplier, WarehouseItem
from warehouse_manager.protocols import Notifier, SupplierGateway
from warehouse_manager.repositories import AbstractRepository, InMemoryWarehouseRepository
from warehouse_manager.services import (
    InventoryService,
    RefillToLevelPolicy,
    ReorderService,
    ReportService,
    ThresholdRule,
)
from warehouse_manager.value_objects import Money

SUPPLIER = Supplier("TechSupply", "orders@techsupply.example")


class FakeWarehouseRepository(AbstractRepository[str, WarehouseItem]):
    """Fake: a simple working implementation (state-based testing)."""

    def __init__(self) -> None:
        self.items: dict[str, WarehouseItem] = {}

    def add(self, entity: WarehouseItem) -> None:
        self.items[entity.code] = entity

    def get(self, key: str) -> WarehouseItem:
        if key not in self.items:
            raise ProductNotFoundError(key)
        return self.items[key]

    def find(self, key: str) -> WarehouseItem | None:
        return self.items.get(key)

    def list(self) -> list[WarehouseItem]:
        return list(self.items.values())

    def remove(self, key: str) -> None:
        del self.items[key]


def test_receive_registers_operation(inventory: InventoryService) -> None:
    operation = inventory.receive("p-002", 10)
    assert inventory.get("P-002").quantity == 13
    assert operation.operation_type == "incoming"
    assert inventory.operations == [operation]


def test_write_off_registers_operation(inventory: InventoryService) -> None:
    inventory.write_off("P-001", 2, reason="damaged")
    assert inventory.get("P-001").quantity == 10
    assert inventory.operations[-1].signed_quantity == -2


def test_insufficient_stock_does_not_register_operation(inventory: InventoryService) -> None:
    with pytest.raises(InsufficientStockError):
        inventory.write_off("P-002", 4)
    assert inventory.get("P-002").quantity == 3
    assert inventory.operations == []


def test_unknown_code_raises_custom_exception(inventory: InventoryService) -> None:
    with pytest.raises(ProductNotFoundError, match="P-404"):
        inventory.receive("P-404", 1)


def test_find_returns_none_for_unknown_code(inventory: InventoryService) -> None:
    assert inventory.find("P-404") is None
    assert inventory.find(" p-003 ") is not None


def test_total_value(inventory: InventoryService) -> None:
    expected = 12 * 28500.0 + 3 * 650.0 + 40 * 199.0
    assert inventory.total_value().amount == pytest.approx(expected)


def test_total_value_of_empty_inventory_is_zero() -> None:
    assert InventoryService(InMemoryWarehouseRepository()).total_value() == Money(0)


def test_low_stock_uses_injected_rule(inventory: InventoryService) -> None:
    assert [item.code for item in inventory.low_stock_items()] == ["P-002"]
    strict_rule = InventoryService(FakeWarehouseRepository(), ThresholdRule(threshold=15))
    for item in inventory.list_items():
        strict_rule.add_item(item)
    assert [item.code for item in strict_rule.low_stock_items()] == ["P-001", "P-002"]


def test_search_by_several_criteria(inventory: InventoryService) -> None:
    result = inventory.search(category="accessories", min_price=500)
    assert [item.code for item in result] == ["P-002"]


def test_sorted_items_and_invalid_key(inventory: InventoryService) -> None:
    by_value = inventory.sorted_items("value", reverse=True)
    assert [item.code for item in by_value] == ["P-001", "P-003", "P-002"]
    with pytest.raises(ValueError, match="Unknown sort key"):
        inventory.sorted_items("color")


def test_duplicate_item_is_rejected(inventory: InventoryService, make_item: ItemFactory) -> None:
    with pytest.raises(DuplicateProductError):
        inventory.add_item(make_item("P-001"))


def test_service_works_with_mock_repository(make_item: ItemFactory) -> None:
    """Interaction testing: the service must ask the repository for the right key."""
    item = make_item("P-005", quantity=1)
    repository = Mock(spec=AbstractRepository)
    repository.get.return_value = item
    service = InventoryService(repository)

    service.receive("p-005", 4)

    repository.get.assert_called_once_with("P-005")
    assert item.quantity == 5


def test_report_service_builds_typed_report(inventory: InventoryService) -> None:
    report = ReportService(inventory).build_report("Lviv")
    assert report["warehouse"] == "Lviv"
    assert report["positions"] == 3
    assert report["total_quantity"] == 55
    assert report["low_stock"] == ["P-002"]


def test_reorder_places_orders_for_low_stock_only(inventory: InventoryService) -> None:
    gateway = Mock(spec=SupplierGateway)
    gateway.place_order.return_value = "PO-42"
    notifier = Mock(spec=Notifier)
    service = ReorderService(inventory, gateway, notifier, RefillToLevelPolicy(20), SUPPLIER)

    orders = service.reorder_low_stock()

    assert orders == {"P-002": "PO-42"}
    gateway.place_order.assert_called_once_with(SUPPLIER, "P-002", 17)
    notifier.notify.assert_called_once_with("Ordered 17 x P-002: PO-42")


def test_reorder_failure_is_wrapped_and_nobody_is_notified(inventory: InventoryService) -> None:
    gateway = Mock(spec=SupplierGateway)
    gateway.place_order.side_effect = ConnectionError("supplier is down")
    notifier = Mock(spec=Notifier)
    service = ReorderService(inventory, gateway, notifier, RefillToLevelPolicy(20), SUPPLIER)

    with pytest.raises(ReorderError) as error_info:
        service.reorder_low_stock()

    assert isinstance(error_info.value.__cause__, ConnectionError)
    notifier.notify.assert_not_called()


def test_reorder_with_side_effect_sequence(inventory: InventoryService) -> None:
    inventory.write_off("P-001", 10)  # P-001 becomes low as well
    gateway = Mock(spec=SupplierGateway)
    gateway.place_order.side_effect = ["PO-1", "PO-2"]
    notifier = MemoryNotifier()
    service = ReorderService(inventory, gateway, notifier, RefillToLevelPolicy(10), SUPPLIER)

    assert service.reorder_low_stock() == {"P-001": "PO-1", "P-002": "PO-2"}
    assert gateway.place_order.call_args_list == [
        call(SUPPLIER, "P-001", 8),
        call(SUPPLIER, "P-002", 7),
    ]
    assert len(notifier.messages) == 2


def test_demo_adapters_follow_protocols() -> None:
    gateway = DemoSupplierGateway()
    assert isinstance(gateway, SupplierGateway)
    assert isinstance(MemoryNotifier(), Notifier)
    assert gateway.place_order(SUPPLIER, "P-001", 3) == "PO-0001"
    assert gateway.place_order(SUPPLIER, "P-002", 1) == "PO-0002"


def test_refill_policy_orders_at_least_minimum(make_item: ItemFactory) -> None:
    policy = RefillToLevelPolicy(target_level=10, minimum_order=5)
    assert policy.quantity_to_order(make_item(quantity=2)) == 8
    assert policy.quantity_to_order(make_item(quantity=9)) == 5
