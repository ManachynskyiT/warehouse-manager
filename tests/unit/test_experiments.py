"""Lab 06 experiments kept in the suite: weak vs strong tests, branch coverage, determinism."""

import random

import pytest

from warehouse_manager.services import classify_stock_level
from warehouse_manager.value_objects import Money


def test_total_value_weak() -> None:
    """WEAK: executes the code but verifies nothing (execution != verification)."""
    Money(19.99) * 3


def test_total_value_strong() -> None:
    """STRONG: checks the result."""
    assert (Money(19.99) * 3).amount == pytest.approx(59.97)


@pytest.mark.parametrize(
    "quantity, minimum_stock, expected",
    [
        (0, 5, "out-of-stock"),
        (3, 5, "low"),
        (5, 5, "ok"),  # without this case the last branch is never executed
    ],
)
def test_classify_stock_level_all_branches(
    quantity: int, minimum_stock: int, expected: str
) -> None:
    assert classify_stock_level(quantity, minimum_stock) == expected


def test_random_data_is_deterministic_with_seed() -> None:
    """Fixed flaky test: randomness is seeded, so the result is the same on every run."""
    rng = random.Random(2026)
    first = [rng.randint(1, 2) for _ in range(5)]
    rng = random.Random(2026)
    assert [rng.randint(1, 2) for _ in range(5)] == first
