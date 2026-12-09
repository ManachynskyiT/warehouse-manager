"""Async dependency is replaced with AsyncMock."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from tests.conftest import ItemFactory
from warehouse_manager.async_reorder import AsyncReorderService
from warehouse_manager.exceptions import ReorderError
from warehouse_manager.models import Supplier
from warehouse_manager.services import RefillToLevelPolicy

SUPPLIER = Supplier("TechSupply", "orders@techsupply.example")


@pytest.mark.asyncio
async def test_async_reorder_places_all_orders(make_item: ItemFactory) -> None:
    provider = AsyncMock()
    provider.place_order.side_effect = ["PO-1", "PO-2"]
    service = AsyncReorderService(provider, RefillToLevelPolicy(10), SUPPLIER)

    results = await service.reorder(
        [make_item("P-001", quantity=2), make_item("P-002", quantity=0)]
    )

    assert [(r.product_code, r.quantity, r.order_id) for r in results] == [
        ("P-001", 8, "PO-1"),
        ("P-002", 10, "PO-2"),
    ]
    assert all(result.ok for result in results)
    assert provider.place_order.await_count == 2
    provider.place_order.assert_any_await(SUPPLIER, "P-002", 10)


@pytest.mark.asyncio
async def test_async_reorder_failure_of_one_item_does_not_stop_others(
    make_item: ItemFactory,
) -> None:
    provider = AsyncMock()
    provider.place_order.side_effect = [ReorderError("rejected"), "PO-2"]
    service = AsyncReorderService(provider, RefillToLevelPolicy(10), SUPPLIER)

    first, second = await service.reorder([make_item("P-001"), make_item("P-002")])

    assert (first.ok, first.error) == (False, "rejected")
    assert (second.ok, second.order_id) == (True, "PO-2")


@pytest.mark.asyncio
async def test_async_reorder_timeout(make_item: ItemFactory) -> None:
    async def slow_order(*args: object) -> str:
        await asyncio.sleep(1)
        return "never"

    provider = AsyncMock()
    provider.place_order.side_effect = slow_order
    service = AsyncReorderService(provider, RefillToLevelPolicy(10), SUPPLIER, timeout=0.01)

    [result] = await service.reorder([make_item("P-001")])

    assert result.error == "timeout"
    assert result.order_id is None
