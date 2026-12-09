"""Immutable value objects of the warehouse domain."""

import re
from dataclasses import dataclass
from functools import total_ordering

from warehouse_manager.exceptions import DomainValidationError

CODE_PATTERN = re.compile(r"^[A-Z]{1,5}-\d{3,7}$")


@total_ordering
@dataclass(frozen=True)
class Money:
    """Amount of money with a currency. Immutable, comparable, supports arithmetic."""

    amount: float
    currency: str = "UAH"

    def __post_init__(self) -> None:
        if self.amount < 0:
            raise DomainValidationError(f"Money amount must be >= 0, got {self.amount}")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise DomainValidationError(f"Invalid currency code {self.currency!r}")
        # frozen=True forbids normal assignment, so object.__setattr__ is used to normalize.
        object.__setattr__(self, "amount", round(float(self.amount), 2))
        object.__setattr__(self, "currency", self.currency.upper())

    @classmethod
    def zero(cls, currency: str = "UAH") -> "Money":
        return cls(0.0, currency)

    def _check_currency(self, other: "Money") -> None:
        if self.currency != other.currency:
            raise DomainValidationError(f"Currency mismatch: {self.currency} and {other.currency}")

    def __add__(self, other: "Money") -> "Money":
        self._check_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __mul__(self, factor: int | float) -> "Money":
        return Money(self.amount * factor, self.currency)

    __rmul__ = __mul__

    def __lt__(self, other: "Money") -> bool:
        self._check_currency(other)
        return self.amount < other.amount

    def __str__(self) -> str:
        return f"{self.amount:.2f} {self.currency}"


@dataclass(frozen=True)
class ProductCode:
    """Validated product code, e.g. P-001."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().upper()
        if not CODE_PATTERN.match(normalized):
            raise DomainValidationError(f"Invalid product code {self.value!r}")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value
