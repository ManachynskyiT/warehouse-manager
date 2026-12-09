# ЛР5. Обробка помилок, файли та серіалізація

Запуск імпорту: `warehouse-manager import --config config.yaml` (або `--strict` / `--tolerant`)
Експерименти: `python benchmarks/experiments_lab05.py`

## Індивідуальне завдання (варіант 10 — імпорт та експорт складських запасів)

Поля: `code, name, quantity, price, category`.

| Вимога варіанта | Реалізація |
|---|---|
| перевіряти code/name, quantity ≥ 0, price ≥ 0, category | `validators.parse_record()` |
| CSV streaming import | `readers.read_csv_rows()` — `csv.DictReader` + generator |
| low-stock threshold із YAML | `config.yaml` → `processing.low_stock_threshold` |
| JSON export | `exporters.JsonExporter` → `output/stock.json`, `output/low_stock.json` |
| log warnings для низьких запасів | `StockImporter.run()` → `logger.warning("low stock: ...")` |
| strict/tolerant mode | `processing.skip_invalid` (`--strict` / `--tolerant` у CLI) |
| atomic export | `exporters.AtomicFileWriter` (`.tmp` + `os.replace`) |

## Архітектура

```
config.yaml ─► load_config() ─► validate_config() ─► AppConfig
data/stock.csv ─► open_rows() ─► read_csv_rows() ─► parse_record() ─┬─ valid ─► WarehouseItem ─► JsonExporter ─► .tmp ─► os.replace ─► output/stock.json
                                                                    └─ invalid ─► RecordValidationError ─► logging ─► skip (tolerant) / abort (strict)
                                                                                                            └─► output/errors.csv
```

## Модулі

| Модуль | Призначення |
|---|---|
| `exceptions.py` | ієрархія: `WarehouseError` → `ConfigurationError`, `DataImportError` (`InputFileError`, `RecordValidationError`), `ExportError`, … |
| `config.py` | dataclass-конфігурація, завантаження YAML, валідація, override через `WAREHOUSE_LOW_STOCK_THRESHOLD` |
| `logging_config.py` | console + `RotatingFileHandler` (`logs/importer.log`) |
| `readers.py` | streaming CSV / JSON Lines, JSON; вибір reader за розширенням |
| `validators.py` | валідація запису з exception chaining (`raise ... from error`) |
| `exporters.py` | власний context manager `AtomicFileWriter`, `JsonExporter`, `Exporter` Protocol, error CSV, summary |
| `import_service.py` | `StockImporter`: статистика valid/invalid, strict/tolerant, попередження про низький запас |
| `main.py` | команда `import`, контрольовані exit codes (2 — config, 3 — input, 4 — invalid data, 5 — export) |

Завдання підвищеної складності: CSV/JSON/JSON Lines через єдиний interface (`open_rows`),
`Exporter` Protocol, автоматичний вибір формату за extension, окремий error CSV,
configurable logging + log rotation, nested configuration, environment-variable override,
atomic export, резервне копіювання existing output (`.bak`), streaming JSON Lines,
configuration schema version, export summary report.

## Результат роботи програми

```
WARNING  low stock: P-002 has 3 item(s)
WARNING  low stock: P-004 has 4 item(s)
WARNING  low stock: P-006 has 2 item(s)
WARNING  low stock: P-009 has 0 item(s)
WARNING  skipped invalid record: line 14: quantity is not an integer: 'wrong'
WARNING  skipped invalid record: line 15: quantity must be >= 0, got -2
WARNING  skipped invalid record: line 16: name is empty
WARNING  skipped invalid record: line 17: unknown category 'cinema'
WARNING  skipped invalid record: line 18: duplicate code P-003
INFO     import finished: {'processed': 17, 'valid': 12, 'invalid': 5, 'exported': 12, 'low_stock': 4}
```

## Експеримент 1. Strict vs tolerant (1000 valid + 10 invalid)

| Параметр | Strict | Tolerant |
|---|---|---|
| Оброблено записів | 101 | 1010 |
| Valid | 100 | 1000 |
| Invalid | 1 | 10 |
| Exported | 0 | 1000 |
| Завершення application | зупинка на рядку 102, exit code 4 | нормальне, exit code 0 |

Strict mode доцільний, коли дані мають бути повністю коректними (фінансова звітність,
інвентаризація): краще нічого не імпортувати, ніж імпортувати частину. Tolerant mode
доцільний для щоденного завантаження великих файлів, де окремі помилкові рядки можна
виправити пізніше за `errors.csv`.

## Експеримент 2. Streaming vs eager

| Records | Eager time, s | Streaming time, s | Eager peak RAM, MB | Streaming peak RAM, MB |
|---|---|---|---|---|
| 10 000 | 0.055 | 0.063 | 4.31 | 0.16 |
| 100 000 | 0.583 | 0.610 | 41.85 | 0.16 |
| 500 000 | 3.547 | 2.726 | 209.24 | 0.16 |

Streaming дає величезну перевагу за пам'яттю (пікове споживання не залежить від розміру
файлу), але не гарантує меншого часу: для 10 000 та 100 000 записів він навіть трохи повільніший.

## Експеримент 3. Exception chaining

```
ValueError: invalid literal for int() with base 10: 'wrong'

The above exception was the direct cause of the following exception:

warehouse_manager.exceptions.RecordValidationError: line 2: quantity is not an integer: 'wrong'
```

`error.__cause__ = ValueError(...)`. Original cause зберігається, щоб під час налагодження
бачити справжню технічну причину, а користувачу показати зрозуміле доменне повідомлення
з номером рядка.

## Експеримент 4. Atomic output

Під час export навмисно викликано `OSError("disk full")`:

- попередній `stock.json` не пошкоджено (1000 records, валідний JSON);
- тимчасовий `stock.json.tmp` видалено;
- exception передано викликачу і зареєстровано (exit code 5 у CLI).

## Експеримент 5. Configuration errors

| Випадок | Поведінка | Exit code |
|---|---|---|
| відсутній config.yaml | `ConfigurationError: Configuration file not found` | 2 |
| неправильний YAML | `ConfigurationError: Invalid YAML ... while parsing a flow sequence` | 2 |
| немає ключа `input` | `ConfigurationError: Invalid configuration: KeyError('input')` | 2 |
| `low_stock_threshold = -1` | `ConfigurationError: low_stock_threshold must be >= 0` | 2 |
| input file відсутній | `InputFileError: Input file not found` | 3 |
| output directory не існує | створюється автоматично, імпорт успішний | 0 |

## Висновок

Власна ієрархія exceptions дозволяє обробляти помилки на потрібному рівні (один запис,
весь файл, конфігурація), exception chaining зберігає технічну причину, `with` і власний
context manager гарантують закриття файлів і відсутність пошкодженого output. Поведінку
програми (поріг низького запасу, режим strict/tolerant, шляхи) можна змінити в
`config.yaml` без редагування Python-коду.
