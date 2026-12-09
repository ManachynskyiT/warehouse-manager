"""Custom iterators and helper generators."""

from collections.abc import Iterable, Iterator
from itertools import count, islice
from typing import Any, TypeVar

T = TypeVar("T")


class CodeRange:
    """Iterable of product codes P-0000001 ... (separate iterable and iterator)."""

    def __init__(self, start: int, stop: int, prefix: str = "P") -> None:
        self.start = start
        self.stop = stop
        self.prefix = prefix

    def __iter__(self) -> "CodeRangeIterator":
        # Every call returns a NEW iterator, so the range can be traversed many times.
        return CodeRangeIterator(self)


class CodeRangeIterator:
    """Iterator over a CodeRange: keeps its own position."""

    def __init__(self, code_range: CodeRange) -> None:
        self._range = code_range
        self._current = code_range.start

    def __iter__(self) -> "CodeRangeIterator":
        return self

    def __next__(self) -> str:
        if self._current >= self._range.stop:
            raise StopIteration
        code = f"{self._range.prefix}-{self._current:07d}"
        self._current += 1
        return code


class BatchIterator(Iterator[list[T]]):
    """Own iterator class: splits any iterable into lists of `size` elements."""

    def __init__(self, items: Iterable[T], size: int) -> None:
        if size <= 0:
            raise ValueError("Batch size must be positive")
        self._items = iter(items)
        self._size = size

    def __iter__(self) -> "BatchIterator[T]":
        return self

    def __next__(self) -> list[T]:
        batch = list(islice(self._items, self._size))
        if not batch:
            raise StopIteration
        return batch


def infinite_codes(prefix: str = "P") -> Iterator[str]:
    """Infinite generator of new product codes; use with islice()."""
    for number in count(1):
        yield f"{prefix}-{number:07d}"


def flatten(tree: Any) -> Iterator[str]:
    """Recursive generator: flatten a nested category tree (dict/list/str) to leaf names."""
    if isinstance(tree, str):
        yield tree
    elif isinstance(tree, dict):
        for name, children in tree.items():
            if children:
                yield from flatten(children)
            else:
                yield name
    else:
        for item in tree:
            yield from flatten(item)
