"""Concrete implementations of the Protocols (adapters to the "outside world")."""

from itertools import count

from warehouse_manager.models import Supplier


class DemoSupplierGateway:
    """Fake supplier system: accepts every order and returns sequential order ids."""

    def __init__(self) -> None:
        self._numbers = count(1)
        self.orders: list[tuple[str, str, int]] = []

    def place_order(self, supplier: Supplier, product_code: str, quantity: int) -> str:
        order_id = f"PO-{next(self._numbers):04d}"
        self.orders.append((supplier.name, product_code, quantity))
        return order_id


class ConsoleNotifier:
    def notify(self, message: str) -> None:
        print(f"[notification] {message}")


class MemoryNotifier:
    """Keeps messages in a list; useful in tests and demos."""

    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)
