"""Lab 02 demo: python -m warehouse_manager.data_processing.main"""

import copy
import json

from warehouse_manager.constants import LOW_STOCK_THRESHOLD
from warehouse_manager.data_processing import analytics, processors
from warehouse_manager.data_processing.data import products
from warehouse_manager.data_processing.decorators import timings


def main() -> None:
    records = copy.deepcopy(products)

    index = processors.create_index(records)
    print("Search by code P-004 (dict index):", index["P-004"]["name"])
    print("Search by code P-008 (linear):", processors.find_linear(records, "P-008"))

    print("\nCategories:", sorted(processors.get_categories(records)))
    print("Positions per category:", dict(processors.count_by_category(records).most_common()))

    groups = processors.group_by_category(records)
    print("Value per category:", analytics.value_by_category(groups))
    print("Nested grouping:", processors.group_nested(records, LOW_STOCK_THRESHOLD))

    is_low = processors.create_low_stock_filter(LOW_STOCK_THRESHOLD)
    print("\nLow stock:", [record["code"] for record in processors.filter_items(records, is_low)])
    in_range = processors.create_price_range_filter((1000.0, 10000.0))
    print(
        "Price 1000..10000:",
        [record["code"] for record in processors.filter_items(records, in_range)],
    )
    print(
        "Office goods:",
        [record["name"] for record in processors.filter_by(records, category="office")],
    )

    print("\nTop-3 by value:")
    for record in analytics.sort_items(records, key=analytics.record_value, reverse=True)[:3]:
        print(f"  {record['code']} {record['name']:24} {analytics.record_value(record):>12.2f}")

    print("\nCheapest 3:", [r["code"] for r in analytics.sort_by_field(records, "price")[:3]])
    print("Price range (min, max):", analytics.price_range(records))
    print("Quantity of P-001 + P-002 + P-003:", analytics.total_quantity(*records[:3]))

    processors.register_operation(index, "receipt", "P-009", 20)
    processors.register_operation(index, "write-off", "P-007", 30)
    try:
        processors.register_operation(index, "write-off", "P-006", 10)
    except ValueError as error:
        print("\nRejected:", error)
    print("Operation history (deque):", list(processors.history))

    new_record = analytics.create_record(code="P-013", name="Printer", price=8700.0, quantity=1)
    records.append(new_record)

    low_and_expensive = analytics.pipeline(
        lambda data: processors.filter_items(data, is_low),
        lambda data: analytics.sort_by_field(data, "price", reverse=True),
    )
    print(
        "\nPipeline (low stock -> sort by price):", [r["code"] for r in low_and_expensive(records)]
    )

    summary = analytics.build_summary(records, LOW_STOCK_THRESHOLD)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"calculate_total_value took {timings['calculate_total_value']:.8f} s")


if __name__ == "__main__":
    main()
