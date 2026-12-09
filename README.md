# Warehouse Manager

[![CI](https://github.com/ManachynskyiT/warehouse-manager-lab10/actions/workflows/ci.yml/badge.svg)](https://github.com/ManachynskyiT/warehouse-manager-lab10/actions/workflows/ci.yml)

Навчальний проєкт з дисципліни «Професійний Python».
Варіант 10 — **система обліку складських запасів**.

## Опис

Сервіс обліку товарів на складі. Для кожної позиції зберігаються код, назва, кількість,
ціна, категорія та мінімальний залишок. Підтримуються:

- надходження товару (receipt) і списання (write-off) — **списати більше, ніж є на залишку, неможливо**;
- пошук товару за кодом, назвою та декількома критеріями;
- загальна вартість складу, статистика за категоріями;
- визначення товарів із низьким запасом і дозамовлення в постачальника;
- історія руху товарів;
- імпорт із CSV/JSON і експорт у JSON;
- REST API (FastAPI) з асинхронною паралельною перевіркою залишків;
- зберігання в SQLite (SQLAlchemy + Alembic);
- оптимізована статистика (NumPy, кешування).

Проєкт розвивався протягом 10 лабораторних робіт: кожна має тег `lab-01` … `lab-10`,
фінальна версія — `v1.0.0`.

## Requirements

- Python 3.11+
- (необов'язково) Docker

## Installation

```bash
git clone https://github.com/ManachynskyiT/warehouse-manager-lab10.git warehouse-manager
cd warehouse-manager
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Linux/macOS:  source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Configuration

Налаштування задаються змінними середовища або файлом `.env` (шаблон — `.env.example`,
сам `.env` не комітиться):

| Змінна | За замовчуванням | Опис |
|---|---|---|
| `APP_NAME` | `Warehouse Manager` | назва сервісу |
| `ENVIRONMENT` (або `APP_ENV`) | `development` | `development` / `test` / `production` |
| `DATABASE_URL` | `sqlite:///warehouse.db` | URL бази даних |
| `LOG_LEVEL` | `INFO` | рівень логування |
| `STOCK_API_URL` | `http://127.0.0.1:8000` | базовий URL для `POST /stock/check` |
| `API_KEY` | не задано | secret; якщо задано — запис через API вимагає заголовок `X-API-Key` |

Імпорт даних налаштовується у `config.yaml` (поріг низького запасу, strict/tolerant режим, шляхи).

## Local run

```bash
alembic upgrade head            # створити схему БД
warehouse-manager serve         # REST API: http://127.0.0.1:8000, Swagger UI: /docs
```

Інші команди CLI:

```bash
warehouse-manager               # демонстраційний сценарій (ЛР1, ЛР4)
warehouse-manager menu          # інтерактивне консольне меню
warehouse-manager import        # імпорт data/stock.csv -> output/*.json (ЛР5)
warehouse-manager db-demo       # робота з БД, транзакції, DB-API (ЛР7)
warehouse-manager --help
```

## Docker run

```bash
docker build -t warehouse-manager:1.0 .
docker run --rm -p 8000:8000 \
    -e ENVIRONMENT=production -e LOG_LEVEL=INFO \
    -v warehouse-data:/app/data \
    warehouse-manager:1.0
curl http://localhost:8000/health
```

Контейнер працює від non-root користувача, при старті застосовує міграції (`alembic upgrade head`),
база SQLite зберігається у volume `/app/data`.

## API

| Метод | Endpoint | Опис |
|---|---|---|
| GET | `/health` | стан сервісу і БД (200 / 503) |
| GET | `/products` | список; `category`, `search`, `sort_by`, `descending`, `limit`, `offset` |
| GET | `/products/{id}` | товар за id (404, якщо немає) |
| POST | `/products` | додати товар (201; 409 — код уже існує; 422 — невалідні дані) |
| PATCH | `/products/{id}` | змінити назву, ціну, категорію, мінімальний залишок |
| DELETE | `/products/{id}` | видалити товар (204) |
| POST | `/products/{id}/incoming` | надходження `{"quantity": 10, "note": "..."}` (201) |
| POST | `/products/{id}/write-off` | списання (201; **409 — понад залишок**) |
| GET | `/products/low-stock` | товари з низьким запасом |
| GET | `/stock/operations` | історія руху; `product_code`, `operation_type`, `limit` |
| GET | `/stock/value` | загальна вартість складу |
| POST | `/stock/check` | асинхронна паралельна перевірка залишків `{"product_ids": [1, 2, 3]}` |

Помилки повертаються у форматі `{"error": "InsufficientStockError", "detail": "..."}`.

Приклад:

```bash
curl -X POST http://127.0.0.1:8000/products -H "Content-Type: application/json" \
     -d '{"code": "P-001", "name": "Laptop", "price": 28500, "quantity": 3}'
curl -X POST http://127.0.0.1:8000/products/1/write-off -H "Content-Type: application/json" \
     -d '{"quantity": 5}'      # 409: Cannot write off 5 item(s) of P-001: only 3 in stock
```

## Tests

```bash
pytest -v                                               # усі тести
pytest -m "not integration"                             # unit
pytest -m integration                                   # integration (БД, API, CLI)
pytest --cov=warehouse_manager --cov-branch --cov-report=term-missing
ruff check . && ruff format --check . && mypy src       # якість коду
```

## CI/CD

GitHub Actions (`.github/workflows/ci.yml`) на кожен push і pull request:

1. `quality` (Python 3.11 / 3.12 / 3.13): `ruff check`, `ruff format --check`, `mypy`, `pytest` з coverage ≥ 80%;
2. `build`: wheel + sdist, встановлення wheel у чистий venv;
3. `docker`: `docker build`, запуск контейнера, перевірка `/health` і API.

## Сценарій демонстрації

1. `warehouse-manager serve` і відкрити `http://127.0.0.1:8000/docs`.
2. `POST /products` — додати товар з кількістю 3 і мінімальним залишком 5.
3. `GET /products/low-stock` — товар у списку низьких залишків.
4. `POST /products/1/incoming` `{"quantity": 10}` — залишок 13, товар зник зі списку low-stock.
5. `POST /products/1/write-off` `{"quantity": 100}` — **409**, залишок не змінився (rollback).
6. `GET /stock/operations` — історія руху; `GET /stock/value` — вартість складу.
7. `POST /stock/check` `{"product_ids": [1, 2, 999]}` — паралельна перевірка, 999 → `HTTP 404`.
8. `GET /health` — стан сервісу і БД.

## Лабораторні роботи

| ЛР | Тема | Де в проєкті | Результати |
|---|---|---|---|
| 1 | Організація Python-проєкту та Git | `models.py`, `services.py`, `main.py` | тег `lab-01` |
| 2 | Структури даних та функціональна декомпозиція | `data_processing/` | [docs/lab02.md](docs/lab02.md) |
| 3 | Ітератори, генератори та потокова обробка | `streaming/` | [docs/lab03.md](docs/lab03.md) |
| 4 | Професійне ООП та система типів | `models.py`, `value_objects.py`, `protocols.py`, `repositories.py`, `services.py`, `dto.py` | [docs/lab04.md](docs/lab04.md) |
| 5 | Обробка помилок, файли та серіалізація | `config.py`, `readers.py`, `validators.py`, `exporters.py`, `import_service.py` | [docs/lab05.md](docs/lab05.md) |
| 6 | Автоматизоване тестування | `tests/` | [docs/lab06.md](docs/lab06.md) |
| 7 | Робота з базами даних | `database.py`, `db_models.py`, `repositories.py`, `stock_service.py`, `dbapi.py`, `migrations/` | [docs/lab07.md](docs/lab07.md) |
| 8 | Мережеве та асинхронне програмування. REST API | `api.py`, `schemas.py`, `external_api.py` | [docs/lab08.md](docs/lab08.md) |
| 9 | Паралельність, багатопроцесність та оптимізація | `analytics.py`, `parallel.py`, `profiling.py`, `benchmarks/` | [docs/lab09.md](docs/lab09.md) |
| 10 | Production Python: Docker, CI/CD | `config.py`, `Dockerfile`, `.github/workflows/ci.yml` | [docs/lab10.md](docs/lab10.md) |

## Project structure

```
warehouse-manager/
├── .github/workflows/ci.yml      # CI pipeline
├── src/warehouse_manager/
│   ├── main.py                   # CLI entry point
│   ├── api.py                    # FastAPI application
│   ├── schemas.py                # Pydantic schemas
│   ├── config.py                 # Settings (env) + YAML import config
│   ├── database.py               # engine, sessions
│   ├── db_models.py              # ORM models: products, stock_operations
│   ├── repositories.py           # repositories (in-memory + SQLAlchemy)
│   ├── stock_service.py          # transactional service layer
│   ├── services.py               # domain services, strategies
│   ├── models.py                 # domain model
│   ├── value_objects.py          # Money, ProductCode
│   ├── protocols.py, dto.py      # interfaces, TypedDict payloads
│   ├── exceptions.py             # exception hierarchy
│   ├── readers.py, validators.py, exporters.py, import_service.py   # import/export
│   ├── external_api.py           # async HTTP client (HTTPX)
│   ├── analytics.py, parallel.py, profiling.py                      # performance
│   ├── data_processing/          # ЛР2
│   └── streaming/                # ЛР3
├── tests/                        # unit + integration tests
├── migrations/                   # Alembic migrations
├── benchmarks/                   # experiments of ЛР2, ЛР3, ЛР5, ЛР9
├── docs/                         # results of the labs
├── data/                         # sample input data
├── Dockerfile, .dockerignore, .env.example, alembic.ini, config.yaml
├── pyproject.toml
└── LICENSE
```

## Author

Student: Маначинський Тарас
Group: ФеП-31
Variant: 10
