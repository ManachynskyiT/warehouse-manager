"""Lab 09: warehouse statistics on a large catalog — baseline (pure Python) and NumPy versions."""

import math
import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

RISK_DAYS = 30


@dataclass
class Catalog:
    """Large stock catalog kept as parallel lists (index = product id)."""

    quantities: list[int]
    prices: list[float]
    minimum_stock: list[int]
    daily_demand: list[float]

    def __len__(self) -> int:
        return len(self.quantities)


@dataclass(frozen=True)
class CatalogArrays:
    quantities: NDArray[np.float64]
    prices: NDArray[np.float64]
    minimum_stock: NDArray[np.float64]
    daily_demand: NDArray[np.float64]

    @classmethod
    def from_catalog(cls, catalog: Catalog) -> "CatalogArrays":
        return cls(
            np.asarray(catalog.quantities, dtype=np.float64),
            np.asarray(catalog.prices, dtype=np.float64),
            np.asarray(catalog.minimum_stock, dtype=np.float64),
            np.asarray(catalog.daily_demand, dtype=np.float64),
        )


@dataclass(frozen=True)
class StockStatistics:
    positions: int
    total_quantity: int
    total_value: float
    mean_value: float
    std_value: float
    low_stock_count: int


def generate_catalog(size: int, seed: int = 42) -> Catalog:
    rng = random.Random(seed)
    return Catalog(
        quantities=[rng.randint(0, 500) for _ in range(size)],
        prices=[round(rng.uniform(10, 50_000), 2) for _ in range(size)],
        minimum_stock=[rng.randint(5, 50) for _ in range(size)],
        daily_demand=[round(rng.uniform(0.5, 25), 2) for _ in range(size)],
    )


# ---------------------------------------------------------------------------
# Catalog statistics
# ---------------------------------------------------------------------------


def catalog_statistics_python(catalog: Catalog) -> StockStatistics:
    """Baseline: explicit Python loops (two passes for the standard deviation)."""
    count = len(catalog)
    if count == 0:
        return StockStatistics(0, 0, 0.0, 0.0, 0.0, 0)
    total_quantity = 0
    total_value = 0.0
    low = 0
    for quantity, price, minimum in zip(
        catalog.quantities, catalog.prices, catalog.minimum_stock, strict=True
    ):
        total_quantity += quantity
        total_value += quantity * price
        if quantity < minimum:
            low += 1
    mean = total_value / count
    squares = 0.0
    for quantity, price in zip(catalog.quantities, catalog.prices, strict=True):
        squares += (quantity * price - mean) ** 2
    return StockStatistics(
        count, total_quantity, total_value, mean, math.sqrt(squares / count), low
    )


def catalog_statistics_numpy(arrays: CatalogArrays) -> StockStatistics:
    """Vectorized version: the loops run inside NumPy (C code)."""
    count = int(arrays.quantities.size)
    if count == 0:
        return StockStatistics(0, 0, 0.0, 0.0, 0.0, 0)
    values = arrays.quantities * arrays.prices
    return StockStatistics(
        positions=count,
        total_quantity=int(arrays.quantities.sum()),
        total_value=float(values.sum()),
        mean_value=float(values.mean()),
        std_value=float(values.std()),
        low_stock_count=int(np.count_nonzero(arrays.quantities < arrays.minimum_stock)),
    )


def low_stock_indices_python(catalog: Catalog) -> list[int]:
    return [
        index
        for index, (quantity, minimum) in enumerate(
            zip(catalog.quantities, catalog.minimum_stock, strict=True)
        )
        if quantity < minimum
    ]


def low_stock_indices_numpy(arrays: CatalogArrays) -> NDArray[np.intp]:
    return np.flatnonzero(arrays.quantities < arrays.minimum_stock)


# ---------------------------------------------------------------------------
# Stock-out risk (the CPU-bound bottleneck)
# ---------------------------------------------------------------------------


def simulate_stock_risk(
    quantity: float, minimum_stock: float, daily_demand: float, days: int = RISK_DAYS
) -> float:
    """Simulate `days` days of seasonal demand; early shortages weigh more.

    Independent for every product, therefore it can be parallelized.
    """
    stock = float(quantity)
    risk = 0.0
    for day in range(days):
        demand = daily_demand * (1.0 + 0.5 * math.sin(day * 0.9 + quantity * 0.01))
        stock = max(stock - demand, 0.0)
        shortage = max(minimum_stock - stock, 0.0)
        risk += shortage * math.exp(-day / days)
    return risk


def risk_scores_python(rows: Sequence[tuple[float, float, float]]) -> list[float]:
    """Baseline: one product after another. rows = (quantity, minimum_stock, daily_demand)."""
    return [simulate_stock_risk(q, m, d) for q, m, d in rows]


def risk_scores_numpy(arrays: CatalogArrays, days: int = RISK_DAYS) -> NDArray[np.float64]:
    """Vectorized simulation: one loop over days, every step processes all products at once."""
    stock = arrays.quantities.copy()
    risk = np.zeros_like(stock)
    phase = arrays.quantities * 0.01
    for day in range(days):
        demand = arrays.daily_demand * (1.0 + 0.5 * np.sin(day * 0.9 + phase))
        stock = np.maximum(stock - demand, 0.0)
        shortage = np.maximum(arrays.minimum_stock - stock, 0.0)
        risk += shortage * math.exp(-day / days)
    return risk


def risk_rows(catalog: Catalog) -> list[tuple[float, float, float]]:
    return list(
        zip(
            map(float, catalog.quantities),
            map(float, catalog.minimum_stock),
            catalog.daily_demand,
            strict=True,
        )
    )


# ---------------------------------------------------------------------------
# Movement journals (receipts / write-offs)
# ---------------------------------------------------------------------------


def generate_journal(size: int, products: int, seed: int = 7) -> list[tuple[int, int]]:
    """(product_index, delta): positive delta = receipt, negative = write-off."""
    rng = random.Random(seed)
    return [
        (rng.randrange(products), rng.choice((1, -1)) * rng.randint(1, 20)) for _ in range(size)
    ]


def write_journal(path: Path, movements: Sequence[tuple[int, int]]) -> Path:
    with path.open("w", encoding="utf-8") as file:
        file.write("product_index,delta\n")
        file.writelines(f"{index},{delta}\n" for index, delta in movements)
    return path


def read_journal(path: Path) -> Counter[int]:
    """Parse a journal file and return the net quantity change per product."""
    net: Counter[int] = Counter()
    with path.open(encoding="utf-8") as file:
        next(file)  # header
        for line in file:
            index, delta = line.split(",")
            net[int(index)] += int(delta)
    return net


def movement_statistics_python(
    journal: Sequence[tuple[int, int]], products: int
) -> tuple[list[int], int, int]:
    """Net change per product, total incoming and total written off."""
    net = [0] * products
    incoming = outgoing = 0
    for index, delta in journal:
        net[index] += delta
        if delta > 0:
            incoming += delta
        else:
            outgoing -= delta
    return net, incoming, outgoing


def movement_statistics_numpy(
    indices: NDArray[np.int64], deltas: NDArray[np.int64], products: int
) -> tuple[NDArray[np.int64], int, int]:
    net = np.bincount(indices, weights=deltas, minlength=products).astype(np.int64)
    incoming = int(deltas[deltas > 0].sum())
    outgoing = int(-deltas[deltas < 0].sum())
    return net, incoming, outgoing


# ---------------------------------------------------------------------------
# The full report — what the application computes; used for profiling
# ---------------------------------------------------------------------------


def build_report_baseline(catalog: Catalog, journal: Sequence[tuple[int, int]]) -> dict[str, float]:
    stats = catalog_statistics_python(catalog)
    low = low_stock_indices_python(catalog)
    _, incoming, outgoing = movement_statistics_python(journal, len(catalog))
    risks = risk_scores_python(risk_rows(catalog))
    return {
        "total_value": stats.total_value,
        "std_value": stats.std_value,
        "low_stock": float(len(low)),
        "incoming": float(incoming),
        "outgoing": float(outgoing),
        "total_risk": sum(risks),
    }
