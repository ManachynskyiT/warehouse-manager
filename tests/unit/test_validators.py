"""Validation of raw records and streaming readers."""

from pathlib import Path

import pytest

from warehouse_manager.exceptions import InputFileError, RecordValidationError
from warehouse_manager.readers import open_rows, read_csv_rows
from warehouse_manager.validators import parse_record

VALID = {
    "code": "p-001",
    "name": " Laptop ",
    "quantity": "12",
    "price": "28500.5",
    "category": "electronics",
}


def test_valid_record_is_converted_to_domain_object() -> None:
    item = parse_record(2, VALID)
    assert (item.code, item.product.name, item.quantity) == ("P-001", "Laptop", 12)
    assert item.product.price.amount == pytest.approx(28500.5)


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("code", "", "code is empty"),
        ("name", "  ", "name is empty"),
        ("quantity", "wrong", "quantity is not an integer"),
        ("quantity", "-1", "quantity must be >= 0"),
        ("price", "abc", "price is not a number"),
        ("price", "-0.01", "price must be >= 0"),
        ("code", "XYZ", "Invalid product code"),
    ],
)
def test_invalid_records(field: str, value: str, message: str) -> None:
    with pytest.raises(RecordValidationError, match=message) as error_info:
        parse_record(7, {**VALID, field: value})
    assert error_info.value.line_number == 7


def test_boundary_values_zero_quantity_and_price_are_valid() -> None:
    item = parse_record(2, {**VALID, "quantity": "0", "price": "0"})
    assert item.quantity == 0
    assert item.product.price.amount == 0


def test_malformed_quantity_keeps_original_cause() -> None:
    with pytest.raises(RecordValidationError) as error_info:
        parse_record(3, {**VALID, "quantity": "12.5"})
    assert isinstance(error_info.value.__cause__, ValueError)


def test_unknown_category_is_rejected_when_categories_are_limited() -> None:
    with pytest.raises(RecordValidationError, match="unknown category"):
        parse_record(2, {**VALID, "category": "cinema"}, allowed_categories={"electronics"})


def test_csv_reader_is_lazy_and_reports_line_numbers(stock_csv: Path) -> None:
    rows = read_csv_rows(stock_csv)
    first_line, first_row = next(rows)
    assert (first_line, first_row["code"]) == (2, "P-001")
    assert len(list(rows)) == 4


def test_missing_columns_raise_input_file_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("code,name\nP-001,Laptop\n", encoding="utf-8")
    with pytest.raises(InputFileError, match="missing columns"):
        list(read_csv_rows(path))


def test_missing_file_raises_input_file_error(tmp_path: Path) -> None:
    with pytest.raises(InputFileError, match="not found") as error_info:
        list(open_rows(tmp_path / "absent.csv"))
    assert isinstance(error_info.value.__cause__, FileNotFoundError)


def test_jsonl_and_json_readers(tmp_path: Path) -> None:
    jsonl = tmp_path / "stock.jsonl"
    jsonl.write_text('{"code": "P-001"}\n\n{broken\n', encoding="utf-8")
    assert list(open_rows(jsonl)) == [
        (1, {"code": "P-001"}),
        (3, {"_error": "invalid JSON: Expecting property name enclosed in double quotes"}),
    ]

    array = tmp_path / "stock.json"
    array.write_text('[{"code": "P-001"}, {"code": "P-002"}]', encoding="utf-8")
    assert [row["code"] for _, row in open_rows(array)] == ["P-001", "P-002"]


def test_unsupported_extension(tmp_path: Path) -> None:
    with pytest.raises(InputFileError, match="Unsupported"):
        open_rows(tmp_path / "stock.xlsx")
