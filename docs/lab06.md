# ЛР6. Автоматизоване тестування Python-програм

Встановлення: `python -m pip install -e ".[dev]"`

```bash
pytest -v                                   # весь test suite
pytest tests/unit/test_models.py            # один файл
pytest tests/unit/test_models.py::test_receive_increases_quantity   # один test
pytest -m "not integration"                 # лише unit tests
pytest -m integration                       # лише integration tests
pytest --cov=warehouse_manager --cov-branch --cov-report=term-missing --cov-report=html
```

## Структура test suite

```
tests/
├── conftest.py                     # fixtures: make_item (factory), inventory, stock_csv, config_file
├── unit/
│   ├── test_models.py              # value objects, Product, WarehouseItem, Warehouse, StockOperation
│   ├── test_services.py            # InventoryService, ReportService, ReorderService, Mock/fake repository
│   ├── test_async_reorder.py       # AsyncReorderService + AsyncMock
│   ├── test_validators.py          # validation, CSV/JSON/JSONL readers
│   ├── test_configuration.py       # YAML config, monkeypatch env variables
│   ├── test_exporters.py           # JSON export, atomic writer (tmp_path)
│   ├── test_data_processing.py     # ЛР2
│   ├── test_streaming.py           # ЛР3
│   └── test_experiments.py         # weak/strong, branch coverage, deterministic randomness
└── integration/
    ├── test_import_pipeline.py     # config.yaml → CSV → validation → JSON files
    └── test_application_flow.py    # receipt → write-off → reorder → report; CLI demo/menu/import
```

## Індивідуальне завдання (варіант 10)

| Що протестувати | Тести |
|---|---|
| створення Product/WarehouseItem та валідація quantity/price | `test_models.py`: `test_product_with_empty_name_is_rejected`, `test_negative_stock_cannot_be_created`, `test_negative_money_is_rejected` |
| операція надходження | `test_receive_increases_quantity`, `test_receive_registers_operation` |
| операція списання | `test_write_off_decreases_quantity`, `test_write_off_registers_operation` |
| insufficient stock | `test_write_off_more_than_stock_raises_and_keeps_quantity`, `test_insufficient_stock_does_not_register_operation` |
| пошук за кодом товару | `test_find_returns_none_for_unknown_code`, `test_unknown_code_raises_custom_exception` |
| загальна вартість складу | `test_total_value` (`pytest.approx`), `test_total_value_of_empty_inventory_is_zero` |
| low-stock positions | `test_low_stock_boundaries` (parametrize), `test_low_stock_uses_injected_rule` |
| boundary та invalid quantity/unit_price | `test_invalid_movement_quantity_is_rejected`, `test_invalid_records`, `test_boundary_values_zero_quantity_and_price_are_valid` |
| CSV streaming import | `test_csv_reader_is_lazy_and_reports_line_numbers`, `test_tolerant_import_exports_valid_records` |
| malformed quantity record | `test_malformed_quantity_keeps_original_cause` |
| JSON export | `test_json_export`, `test_atomic_writer_keeps_previous_file_on_error` |
| configuration low-stock threshold | `test_environment_variable_overrides_threshold`, `test_threshold_from_configuration_changes_result` |
| WarehouseRepository через Mock/fake | `test_service_works_with_mock_repository`, `FakeWarehouseRepository` |
| supplier/reorder service через Mock із side_effect | `test_reorder_failure_is_wrapped_and_nobody_is_notified`, `test_reorder_with_side_effect_sequence` |
| async reorder provider через AsyncMock | `test_async_reorder_places_all_orders`, `..._failure_of_one_item_...`, `..._timeout` |
| integration stock flow | `test_stock_flow_receipt_write_off_reorder_report` |

## Відповідність вимогам

| Вимога | Кількість / де |
|---|---|
| ≥ 15 unit tests | 111 |
| ≥ 3 integration tests | 8 (`@pytest.mark.integration`) |
| ≥ 3 fixtures | `make_item` (fixture factory), `inventory`, `stock_csv`, `config_file`, `records`, `stock_file`, `movements_file` |
| ≥ 2 parameterized functions | 8 (`test_low_stock_boundaries`, `test_invalid_records`, `test_broken_configurations`, …) |
| `pytest.raises` + custom exception | `InsufficientStockError`, `RecordValidationError`, `ConfigurationError`, `ReorderError`, … |
| `pytest.approx` | `test_total_value`, `test_item_total_value`, `test_money_addition_and_multiplication` |
| `tmp_path` | `stock_csv`, `config_file`, `test_exporters.py` |
| `monkeypatch` | `setenv`/`delenv` у `test_configuration.py`, `builtins.input` і `chdir` в integration tests |
| Mock, `return_value`, `side_effect`, interaction assertion | `test_services.py` (`assert_called_once_with`, `assert_not_called`, `call_args_list`) |
| AsyncMock | `test_async_reorder.py` (`await_count`, `assert_any_await`) |
| coverage, branch coverage | `[tool.coverage]` у `pyproject.toml`, `fail_under = 80` |

## Результат

```
119 passed in 1.17s
TOTAL   1379 statements, 53 missed, 248 branches, 28 partial   95%
Required test coverage of 80.0% reached. Total coverage: 94.90%
```

## Експерименти

**1. Weak vs strong tests.** `test_total_value_weak` лише викликає `Money(19.99) * 3` і пройде
навіть якщо множення повертає неправильний результат. `test_total_value_strong` перевіряє
`amount == pytest.approx(59.97)`. Висновок: execution ≠ verification.

**2. Coverage без assertions.** Weak test дає таке саме покриття рядків `Money.__mul__`, як і
strong test, але не знаходить помилку. Coverage показує, що код виконувався, а не що результат
перевірено.

**3. Branch coverage** (`classify_stock_level`):

| Тести | Missing | Partial branches |
|---|---|---|
| quantity 0 і 3 | рядок `return "ok"` | 1 |
| + quantity 5 (межа `quantity == minimum_stock`) | — | 0 |

**4. Mock vs fake.**

| Критерій | Mock (`Mock(spec=AbstractRepository)`) | Fake (`FakeWarehouseRepository`) |
|---|---|---|
| readability | потрібно налаштувати `return_value` | працює як справжній репозиторій |
| state testing | незручно | природно (перевіряємо `items`) |
| interaction testing | природно (`assert_called_once_with`) | потрібен додатковий код |
| reuse | налаштовується в кожному тесті | один клас для багатьох тестів |
| coupling до implementation | високий (тест знає, які методи викликаються) | низький |

**5. Flaky test.** Тест `assert random.randint(1, 2) == 1` проходить приблизно в половині
запусків, тому падіння нічого не говорить про якість коду і знецінює CI. Виправлено:
`random.Random(seed)` — результат однаковий при кожному запуску (`test_random_data_is_deterministic_with_seed`,
`test_generated_dataset_is_deterministic`).

**6. tmp_path isolation.** `tests/unit/test_exporters.py` запущено 3 рази поспіль — щоразу
`5 passed`, кожен запуск отримує новий тимчасовий каталог, після тестів `git status` не
показує нових файлів у репозиторії.

**7. Failure path.** `test_reorder_failure_is_wrapped_and_nobody_is_notified`: при
`gateway.place_order.side_effect = ConnectionError(...)` перевіряється не лише `ReorderError`
з `__cause__`, а й відсутність небажаної взаємодії — `notifier.notify.assert_not_called()`.

## Мінімальна матриця тестування (для `WarehouseItem.write_off`)

| Категорія | Тест |
|---|---|
| Normal | списання 2 з 12 |
| Minimum boundary | списання 1; кількість 0 відхиляється |
| Maximum boundary | списання всього залишку (10 з 10) |
| Invalid type/value | 0, -1, 2.5, "3", True |
| Missing data | невідомий код → `ProductNotFoundError` |
| Dependency failure | помилка постачальника → `ReorderError` |
| State transition | списання понад залишок → стан не змінюється |
