"""Inheritance vs composition: the same behavior (rendering a stock table) built two ways.

Inheritance:  ReportWriter (ABC, template method) -> CsvReportWriter / MarkdownReportWriter
Composition:  ComposedReportWriter HAS a RowFormatter (CsvRowFormatter / MarkdownRowFormatter)
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import Protocol

from warehouse_manager.models import WarehouseItem

COLUMNS: tuple[str, ...] = ("code", "name", "quantity", "price", "value")


def item_row(item: WarehouseItem) -> tuple[str, ...]:
    return (
        item.code,
        item.product.name,
        str(item.quantity),
        f"{item.product.price.amount:.2f}",
        f"{item.total_value.amount:.2f}",
    )


# ---------- Inheritance ----------


class ReportWriter(ABC):
    """Template method: render() is fixed, subclasses override the formatting steps."""

    def render(self, items: Iterable[WarehouseItem]) -> str:
        lines = [self.format_header(COLUMNS)]
        lines.extend(self.format_row(item_row(item)) for item in items)
        return "\n".join(lines)

    @abstractmethod
    def format_header(self, columns: tuple[str, ...]) -> str: ...

    @abstractmethod
    def format_row(self, values: tuple[str, ...]) -> str: ...


class CsvReportWriter(ReportWriter):
    def format_header(self, columns: tuple[str, ...]) -> str:
        return ",".join(columns)

    def format_row(self, values: tuple[str, ...]) -> str:
        return ",".join(values)


class MarkdownReportWriter(ReportWriter):
    def format_header(self, columns: tuple[str, ...]) -> str:
        return "| " + " | ".join(columns) + " |\n|" + "---|" * len(columns)

    def format_row(self, values: tuple[str, ...]) -> str:
        return "| " + " | ".join(values) + " |"


# ---------- Composition ----------


class RowFormatter(Protocol):
    def header(self, columns: tuple[str, ...]) -> str: ...

    def row(self, values: tuple[str, ...]) -> str: ...


class CsvRowFormatter:
    def header(self, columns: tuple[str, ...]) -> str:
        return ",".join(columns)

    def row(self, values: tuple[str, ...]) -> str:
        return ",".join(values)


class MarkdownRowFormatter:
    def header(self, columns: tuple[str, ...]) -> str:
        return "| " + " | ".join(columns) + " |\n|" + "---|" * len(columns)

    def row(self, values: tuple[str, ...]) -> str:
        return "| " + " | ".join(values) + " |"


class ComposedReportWriter:
    """Has a formatter; the formatter can be replaced at runtime without subclassing."""

    def __init__(self, formatter: RowFormatter) -> None:
        self.formatter = formatter

    def render(self, items: Iterable[WarehouseItem]) -> str:
        lines = [self.formatter.header(COLUMNS)]
        lines.extend(self.formatter.row(item_row(item)) for item in items)
        return "\n".join(lines)
