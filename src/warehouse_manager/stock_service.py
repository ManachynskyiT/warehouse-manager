"""Database-backed service layer. Every public write method is one transaction."""

import logging
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from warehouse_manager.db_models import ProductModel, StockOperationModel
from warehouse_manager.exceptions import (
    DuplicateProductError,
    InsufficientStockError,
)
from warehouse_manager.models import validate_quantity
from warehouse_manager.repositories import ProductRepository, StockOperationRepository
from warehouse_manager.value_objects import ProductCode

logger = logging.getLogger(__name__)

R = TypeVar("R")


class StockService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.products = ProductRepository(session)
        self.operations = StockOperationRepository(session)

    def _transaction(self, work: Callable[[], R]) -> R:
        """Run `work` atomically: COMMIT on success, ROLLBACK on any exception."""
        try:
            result = work()
            self.session.commit()
            return result
        except Exception as error:
            self.session.rollback()
            logger.info("transaction rolled back: %r", error)
            raise

    # ---------- CRUD ----------

    def create_product(
        self,
        code: str,
        name: str,
        price: float,
        quantity: int = 0,
        category: str = "general",
        minimum_stock: int = 5,
    ) -> ProductModel:
        normalized = ProductCode(code).value

        def work() -> ProductModel:
            product = ProductModel(
                code=normalized,
                name=name,
                price=price,
                quantity=quantity,
                category=category,
                minimum_stock=minimum_stock,
            )
            try:
                return self.products.add(product)
            except IntegrityError as error:
                if "UNIQUE" in str(error.orig).upper():
                    raise DuplicateProductError(normalized) from error
                raise

        return self._transaction(work)

    def update_product(self, product_id: int, **fields: object) -> ProductModel:
        return self._transaction(
            lambda: self.products.update(self.products.get(product_id), **fields)
        )

    def change_price(self, code: str, price: float) -> ProductModel:
        return self._transaction(
            lambda: self.products.update(self.products.get_by_code(code), price=price)
        )

    def delete_product(self, product_id: int) -> None:
        self._transaction(lambda: self.products.delete(self.products.get(product_id)))

    # ---------- stock movements (transactions) ----------

    def receive(self, code: str, quantity: int, note: str | None = None) -> StockOperationModel:
        """UPDATE products.quantity + INSERT stock_operations in one transaction."""
        validate_quantity(quantity)

        def work() -> StockOperationModel:
            product = self.products.get_by_code(code)
            product.quantity += quantity
            return self.operations.add(
                StockOperationModel(
                    product=product,
                    operation_type="incoming",
                    quantity=quantity,
                    quantity_after=product.quantity,
                    note=note,
                )
            )

        return self._transaction(work)

    def write_off(self, code: str, quantity: int, note: str | None = None) -> StockOperationModel:
        """Write-off beyond the stock is forbidden: the whole transaction is rolled back."""
        validate_quantity(quantity)

        def work() -> StockOperationModel:
            product = self.products.get_by_code(code)
            product.quantity -= quantity
            if product.quantity < 0:
                raise InsufficientStockError(product.code, quantity, product.quantity + quantity)
            return self.operations.add(
                StockOperationModel(
                    product=product,
                    operation_type="write-off",
                    quantity=quantity,
                    quantity_after=product.quantity,
                    note=note,
                )
            )

        return self._transaction(work)

    # ---------- queries ----------

    def get_product(self, product_id: int) -> ProductModel:
        return self.products.get(product_id)

    def find(self, code: str) -> ProductModel:
        return self.products.get_by_code(code)

    def search(self, text: str) -> list[ProductModel]:
        return self.products.list_all(name_contains=text)

    def warehouse_value(self) -> float:
        return self.products.total_value()

    def low_stock(self) -> list[ProductModel]:
        return self.products.low_stock()

    def history(self, code: str | None = None) -> list[StockOperationModel]:
        return self.operations.history(product_code=code)
