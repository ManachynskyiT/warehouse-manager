# Warehouse Manager

Навчальний проєкт з дисципліни «Професійний Python».
Варіант 10 — **система обліку складських запасів**.

## Опис

Консольний застосунок для обліку товарів на складі. Для кожної позиції зберігаються
код, назва, кількість і ціна. Підтримуються:

- надходження товару (receipt);
- списання товару (write-off) — списати більше, ніж є на залишку, неможливо;
- пошук товару за кодом та за декількома критеріями;
- розрахунок загальної вартості складу;
- визначення товарів із низьким запасом;
- сортування та статистика.

## Requirements

Python 3.11+

## Installation

```bash
python -m venv .venv
```

Активувати середовище:

```bash
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate
```

Встановити пакет в editable mode:

```bash
python -m pip install -e .
```

## Run

Демонстраційний сценарій:

```bash
python -m warehouse_manager.main
```

або через console command:

```bash
warehouse-manager
```

Інтерактивне меню:

```bash
warehouse-manager --menu
```

## Лабораторні роботи

| ЛР | Тема | Де в проєкті | Звіт/результати |
|---|---|---|---|
| 1 | Організація Python-проєкту та Git | `models.py`, `services.py`, `main.py` | — |
| 2 | Структури даних та функціональна декомпозиція | `data_processing/` | [docs/lab02.md](docs/lab02.md) |
| 3 | Ітератори, генератори та потокова обробка | `streaming/` | [docs/lab03.md](docs/lab03.md) |
| 4 | Професійне ООП та система типів | `models.py`, `value_objects.py`, `protocols.py`, `repositories.py`, `services.py`, `dto.py` | [docs/lab04.md](docs/lab04.md) |
| 5 | Обробка помилок, файли та серіалізація | `config.py`, `readers.py`, `validators.py`, `exporters.py`, `import_service.py`, `config.yaml` | [docs/lab05.md](docs/lab05.md) |
| 6 | Автоматизоване тестування | `tests/` | [docs/lab06.md](docs/lab06.md) |
| 7 | Робота з базами даних | `database.py`, `db_models.py`, `repositories.py`, `stock_service.py`, `dbapi.py`, `migrations/` | [docs/lab07.md](docs/lab07.md) |
| 8 | Мережеве та асинхронне програмування. REST API | `api.py`, `schemas.py`, `external_api.py` | [docs/lab08.md](docs/lab08.md) |
| 9 | Паралельність, багатопроцесність та оптимізація | `analytics.py`, `parallel.py`, `profiling.py`, `benchmarks/` | [docs/lab09.md](docs/lab09.md) |

Демонстрація ЛР2: `python -m warehouse_manager.data_processing.main`
Benchmark ЛР2: `python benchmarks/benchmark_lab02_search.py`
Демонстрація ЛР3: `python -m warehouse_manager.streaming.main`
Експеримент ЛР3: `python benchmarks/benchmark_lab03_eager_lazy.py`

## Project structure

```
warehouse-manager/
├── pyproject.toml
├── README.md
├── .gitignore
├── src/
│   └── warehouse_manager/
│       ├── __init__.py
│       ├── constants.py    # configuration constants (low-stock threshold)
│       ├── exceptions.py   # custom exceptions
│       ├── models.py       # Product data model
│       ├── services.py     # business logic
│       └── main.py         # application entry point
└── tests/
```

## Author

Student: Маначинський Тарас
Group: ФеП-31
Variant: 10
