"""Asynchronous reorder: request quotes/orders from an async supplier provider concurrently."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from warehouse_manager.exceptions import ReorderError
from warehouse_manager.models import Supplier, WarehouseItem
from warehouse_manager.protocols import ReorderPolicy

logger = logging.getLogger(__name__)


class AsyncReorderProvider(Protocol):
    """Async supplier API (e.g. an HTTP service)."""

    async def place_order(self, supplier: Supplier, product_code: str, quantity: int) -> str: ...


@dataclass(frozen=True)
class ReorderResult:
    product_code: str
    quantity: int
    order_id: str | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class AsyncReorderService:
    """Places orders for many low-stock items concurrently with asyncio.gather."""

    def __init__(
        self,
        provider: AsyncReorderProvider,
        policy: ReorderPolicy,
        supplier: Supplier,
        timeout: float = 5.0,
    ) -> None:
        self._provider = provider
        self._policy = policy
        self._supplier = supplier
        self._timeout = timeout

    async def _order_one(self, item: WarehouseItem) -> ReorderResult:
        quantity = self._policy.quantity_to_order(item)
        try:
            order_id = await asyncio.wait_for(
                self._provider.place_order(self._supplier, item.code, quantity),
                timeout=self._timeout,
            )
        except TimeoutError:
            logger.warning("reorder of %s timed out", item.code)
            return ReorderResult(item.code, quantity, None, "timeout")
        except ReorderError as error:
            logger.warning("reorder of %s failed: %s", item.code, error)
            return ReorderResult(item.code, quantity, None, str(error))
        return ReorderResult(item.code, quantity, order_id)

    async def reorder(self, items: list[WarehouseItem]) -> list[ReorderResult]:
        return list(await asyncio.gather(*(self._order_one(item) for item in items)))
