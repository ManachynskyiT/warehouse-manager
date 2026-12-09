"""Lab 03 demo: python -m warehouse_manager.streaming.main [input.csv] [movements.csv]"""

import sys
from itertools import islice
from pathlib import Path

from warehouse_manager.constants import LOW_STOCK_THRESHOLD
from warehouse_manager.streaming import analytics, filters
from warehouse_manager.streaming.iterators import BatchIterator, CodeRange, flatten, infinite_codes
from warehouse_manager.streaming.parsers import PipelineStats
from warehouse_manager.streaming.pipeline import batched, build_pipeline, export_stream

DATA_DIR = Path("data")


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    input_path = Path(args[0]) if args else DATA_DIR / "input.csv"
    movements_path = Path(args[1]) if len(args) > 1 else DATA_DIR / "movements.csv"

    stats = PipelineStats()
    summary = analytics.summarize(build_pipeline(input_path, stats, movements_path))
    print("Summary after receipts/write-offs:")
    print(f"  positions={summary.positions}, quantity={summary.total_quantity}")
    print(f"  total value={summary.total_value:.2f}")
    print(f"  min price={summary.min_price}, max price={summary.max_price}")
    print(f"  valid records={stats.valid}, invalid records={stats.invalid}")
    for error in stats.errors:
        print(f"    ! {error}")

    found = filters.find_by_code(build_pipeline(input_path, PipelineStats()), "P-004")
    print("\nFind P-004 (early termination):", found)

    low = filters.filter_low_stock(
        build_pipeline(input_path, PipelineStats(), movements_path), LOW_STOCK_THRESHOLD
    )
    print("Low stock:", [record.code for record in low])

    print("\nBatches of 4 records:")
    for number, batch in enumerate(batched(build_pipeline(input_path, PipelineStats()), 4), 1):
        print(f"  batch {number}: {[record.code for record in batch]}")

    print(
        "First 3 running total values:",
        [
            round(value, 2)
            for value in islice(
                analytics.running_total_value(build_pipeline(input_path, PipelineStats())), 3
            )
        ],
    )

    print("\nOwn iterable CodeRange(1, 4):", list(CodeRange(1, 4)))
    print("BatchIterator(range(7), 3):", list(BatchIterator(range(7), 3)))
    print("Infinite generator + islice:", list(islice(infinite_codes("NEW"), 3)))
    tree = {"electronics": {"computers": ["laptops", "monitors"], "phones": None}, "office": None}
    print("Recursive flatten (yield from):", list(flatten(tree)))

    output = Path("output") / "low_stock.csv"
    written = export_stream(
        filters.filter_low_stock(
            build_pipeline(input_path, PipelineStats(), movements_path), LOW_STOCK_THRESHOLD
        ),
        output,
    )
    print(f"\nStreaming export: {written} low-stock rows written to {output}")


if __name__ == "__main__":
    main()
