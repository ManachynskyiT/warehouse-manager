"""Repositories: generic in-memory implementation (Lab 04) and SQLAlchemy (Lab 07)."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Hashable, Iterator
from typing import Generic, TypeVar

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from warehouse_manager.db_models import ProductModel, StockOperationModel
from warehouse_manager.exceptions import DuplicateProductError, ProductNotFoundError
from warehouse_manager.models import WarehouseItem

K = TypeVar("K", bound=Hashable)  # bound TypeVar: any hashable key
T = TypeVar("T")


class AbstractRepository(ABC, Generic[K, T]):
    """Storage-agnostic repository interface."""

    @abstractmethod
    def add(self, entity: T) -> None: ...

    @abstractmethod
    def get(self, key: K) -> T: ...

    @abstractmethod
    def find(self, key: K) -> T | None: ...

    @abstractmethod
    def list(self) -> list[T]: ...

    @abstractmethod
    def remove(self, key: K) -> None: ...


class InMemoryRepository(AbstractRepository[K, T]):
    """Generic repository keeping entities in a dict. key_of extracts the key of an entity."""

    def __init__(self, key_of: Callable[[T], K]) -> None:
        self._key_of = key_of
        self._storage: dict[K, T] = {}

    def add(self, entity: T) -> None:
        key = self._key_of(entity)
        if key in self._storage:
            raise DuplicateProductError(str(key))
        self._storage[key] = entity

    def get(self, key: K) -> T:
        entity = self.find(key)
        if entity is None:
            raise ProductNotFoundError(str(key))
        return entity

    def find(self, key: K) -> T | None:
        return self._storage.get(key)

    def list(self) -> list[T]:
        return list(self._storage.values())

    def remove(self, key: K) -> None:
        if self._storage.pop(key, None) is None:
            raise ProductNotFoundError(str(key))

    def __len__(self) -> int:
        return len(self._storage)

    def __contains__(self, key: object) -> bool:
        return key in self._storage

    def __iter__(self) -> Iterator[T]:
        return iter(self._storage.values())


class InMemoryWarehouseRepository(InMemoryRepository[str, WarehouseItem]):
    """Repository of stock positions keyed by product code."""

    def __init__(self) -> None:
        super().__init__(key_of=lambda item: item.code)

    def find(self, key: str) -> WarehouseItem | None:
        return super().find(key.strip().upper())


# ---------------------------------------------------------------------------
# Lab 07: persistence layer on SQLAlchemy ORM
# ---------------------------------------------------------------------------

PRODUCT_SORT_FIELDS = ("code", "name", "quantity", "price", "category")


class ProductRepository:
    """CRUD and queries of the `products` table. Does not commit: the service owns transactions."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, product: ProductModel) -> ProductModel:
        self.session.add(product)
        self.session.flush()  # assigns product.id, checks constraints
        return product

    def get(self, product_id: int) -> ProductModel:
        product = self.session.get(ProductModel, product_id)
        if product is None:
            raise ProductNotFoundError(str(product_id))
        return product

    def find_by_code(self, code: str) -> ProductModel | None:
        statement = select(ProductModel).where(ProductModel.code == code.strip().upper())
        return self.session.scalars(statement).one_or_none()

    def get_by_code(self, code: str) -> ProductModel:
        product = self.find_by_code(code)
        if product is None:
            raise ProductNotFoundError(code)
        return product

    def list_all(
        self,
        category: str | None = None,
        name_contains: str | None = None,
        sort_by: str = "code",
        descending: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[ProductModel]:
        """Filtering, sorting and pagination are executed by the database."""
        if sort_by not in PRODUCT_SORT_FIELDS:
            raise ValueError(f"Unknown sort field {sort_by!r}")
        statement = select(ProductModel)
        if category is not None:
            statement = statement.where(ProductModel.category == category)
        if name_contains:
            pattern = f"%{name_contains}%"
            statement = statement.where(
                or_(ProductModel.name.ilike(pattern), ProductModel.code.ilike(pattern))
            )
        column = getattr(ProductModel, sort_by)
        statement = statement.order_by(column.desc() if descending else column.asc())
        statement = statement.offset(offset)
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement))

    def update(self, product: ProductModel, **fields: object) -> ProductModel:
        for name, value in fields.items():
            if name not in {"name", "price", "category", "minimum_stock"}:
                raise ValueError(f"Field {name!r} cannot be updated directly")
            setattr(product, name, value)
        self.session.flush()
        return product

    def delete(self, product: ProductModel) -> None:
        self.session.delete(product)
        self.session.flush()

    def low_stock(self) -> list[ProductModel]:
        statement = (
            select(ProductModel)
            .where(ProductModel.quantity < ProductModel.minimum_stock)
            .order_by(ProductModel.quantity, ProductModel.code)
        )
        return list(self.session.scalars(statement))

    def total_value(self) -> float:
        """SUM(quantity * price) in SQL."""
        statement = select(func.coalesce(func.sum(ProductModel.quantity * ProductModel.price), 0))
        return round(float(self.session.scalar(statement) or 0), 2)

    def value_by_category(self) -> dict[str, tuple[int, float]]:
        """GROUP BY category -> (COUNT, SUM of value)."""
        statement = (
            select(
                ProductModel.category,
                func.count(ProductModel.id),
                func.sum(ProductModel.quantity * ProductModel.price),
            )
            .group_by(ProductModel.category)
            .order_by(ProductModel.category)
        )
        return {
            category: (count, round(float(value or 0), 2))
            for category, count, value in self.session.execute(statement)
        }

    def count(self) -> int:
        return int(self.session.scalar(select(func.count(ProductModel.id))) or 0)


class StockOperationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, operation: StockOperationModel) -> StockOperationModel:
        self.session.add(operation)
        self.session.flush()
        return operation

    def history(
        self,
        product_code: str | None = None,
        operation_type: str | None = None,
        limit: int = 100,
    ) -> list[StockOperationModel]:
        """Movement history; JOIN with products to filter by product code."""
        statement = select(StockOperationModel).join(StockOperationModel.product)
        if product_code is not None:
            statement = statement.where(ProductModel.code == product_code.strip().upper())
        if operation_type is not None:
            statement = statement.where(StockOperationModel.operation_type == operation_type)
        statement = statement.order_by(StockOperationModel.id).limit(limit)
        return list(self.session.scalars(statement))

    def totals_by_type(self) -> dict[str, int]:
        statement = select(
            StockOperationModel.operation_type, func.sum(StockOperationModel.quantity)
        ).group_by(StockOperationModel.operation_type)
        return {kind: int(total) for kind, total in self.session.execute(statement)}
