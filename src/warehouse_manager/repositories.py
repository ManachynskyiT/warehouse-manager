"""Repository abstraction and a generic in-memory implementation."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Hashable, Iterator
from typing import Generic, TypeVar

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
