"""Lab 02 experiment: search by code in a list (O(n)) vs a dict index (O(1)).

Run: python benchmarks/benchmark_lab02_search.py
"""

import random
import timeit

from warehouse_manager.data_processing.data import generate_products
from warehouse_manager.data_processing.processors import create_index, find_linear

SIZES = (1_000, 10_000, 100_000)
LOOKUPS = 1_000


def measure(size: int) -> tuple[float, float, float, float]:
    """Return mean ms per lookup for list/dict/set and index build time in ms."""
    records = generate_products(size)
    index = create_index(records)
    codes_set = set(index)
    rng = random.Random(1)
    wanted = [f"P-{rng.randint(1, size):07d}" for _ in range(LOOKUPS)]

    list_time = timeit.timeit(lambda: [find_linear(records, code) for code in wanted], number=1)
    dict_time = timeit.timeit(lambda: [index.get(code) for code in wanted], number=1)
    set_time = timeit.timeit(lambda: [code in codes_set for code in wanted], number=1)
    build_time = timeit.timeit(lambda: create_index(records), number=1)
    per_lookup = 1000 / LOOKUPS
    return list_time * per_lookup, dict_time * per_lookup, set_time * per_lookup, build_time * 1000


def main() -> None:
    print(
        f"{'Records':>8} | {'list search, ms':>16} | {'dict search, ms':>16} | "
        f"{'set membership, ms':>18} | {'index build, ms':>15}"
    )
    for size in SIZES:
        list_ms, dict_ms, set_ms, build_ms = measure(size)
        print(
            f"{size:>8} | {list_ms:>16.5f} | {dict_ms:>16.6f} | {set_ms:>18.6f} | {build_ms:>15.3f}"
        )


if __name__ == "__main__":
    main()
