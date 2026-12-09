"""Lab 02 module: collections, closures and decorators."""

import copy

import pytest

from warehouse_manager.data_processing import analytics, processors
from warehouse_manager.data_processing.data import generate_products, products
from warehouse_manager.data_processing.decorators import log_call, measure_time, timings


@pytest.fixture
def records() -> list[dict[str, object]]:
    return copy.deepcopy(products)


def test_linear_search_and_index_give_same_result(records: list[dict[str, object]]) -> None:
    index = processors.create_index(records)
    assert processors.find_linear(records, "P-008") is index["P-008"]
    assert processors.find_linear(records, "P-999") is None


def test_grouping_and_counting(records: list[dict[str, object]]) -> None:
    groups = processors.group_by_category(records)
    counts = processors.count_by_category(records)
    assert {category: len(items) for category, items in groups.items()} == dict(counts)
    assert processors.get_categories(records) == set(counts)


def test_closure_remembers_threshold(records: list[dict[str, object]]) -> None:
    is_low = processors.create_low_stock_filter(5)
    assert [r["code"] for r in processors.filter_items(records, is_low)] == [
        "P-002",
        "P-004",
        "P-006",
        "P-009",
    ]


def test_register_operation_and_history(records: list[dict[str, object]]) -> None:
    index = processors.create_index(records)
    processors.history.clear()
    processors.register_operation(index, "receipt", "P-009", 20)
    with pytest.raises(ValueError, match="Insufficient stock"):
        processors.register_operation(index, "write-off", "P-006", 10)
    assert index["P-009"]["quantity"] == 20
    assert list(processors.history) == [("receipt", "P-009", 20)]


def test_aggregations(records: list[dict[str, object]]) -> None:
    assert analytics.price_range(records) == (180.0, 28500.0)
    assert analytics.find_most_valuable(records)["code"] == "P-001"  # type: ignore[index]
    assert analytics.total_quantity(*records[:2]) == 15
    assert analytics.calculate_total_value([]) == 0
    assert "calculate_total_value" in timings


def test_create_record_with_kwargs() -> None:
    record = analytics.create_record(code="P-100", name="Lamp", price=300.0)
    assert record["quantity"] == 0
    with pytest.raises(ValueError, match="Missing required fields"):
        analytics.create_record(name="No code")


def test_pipeline_composes_stages(records: list[dict[str, object]]) -> None:
    is_low = processors.create_low_stock_filter(5)
    run = analytics.pipeline(
        lambda data: processors.filter_items(data, is_low),
        lambda data: analytics.sort_by_field(data, "price", reverse=True),
    )
    assert [r["code"] for r in run(records)] == ["P-004", "P-006", "P-009", "P-002"]


def test_decorators_keep_function_metadata(capsys: pytest.CaptureFixture[str]) -> None:
    @log_call(prefix="TEST")
    @measure_time
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    assert add(2, b=3) == 5
    assert add.__name__ == "add"
    assert "[TEST] add(2, b=3)" in capsys.readouterr().out


def test_generated_dataset_is_deterministic() -> None:
    assert generate_products(3, seed=1) == generate_products(3, seed=1)
    assert len(generate_products(100)) == 100
