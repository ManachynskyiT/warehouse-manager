# ЛР8. Мережеве та асинхронне програмування. REST API

```bash
alembic upgrade head
warehouse-manager serve                      # або: uvicorn warehouse_manager.api:app --reload
# документація OpenAPI: http://127.0.0.1:8000/docs
pytest tests/integration/test_api.py tests/unit/test_external_api.py -v
```

## Індивідуальне завдання (варіант 10 — система обліку складських запасів)

Ресурси: `products`, `stock_operations`.

| Endpoint | Метод | Опис | Статус-коди |
|---|---|---|---|
| `/products` | GET | список; query: `category`, `search`, `sort_by`, `descending`, `limit`, `offset` | 200, 422 |
| `/products/{id}` | GET | один товар | 200, 404 |
| `/products` | POST | додавання товару | 201, 409, 422 |
| `/products/{id}` | PATCH | зміна назви / **ціни** / категорії / мінімального запасу | 200, 404, 422 |
| `/products/{id}` | DELETE | видалення (разом з історією) | 204, 404 |
| `/products/{id}/incoming` | POST | надходження | 201, 404, 422 |
| `/products/{id}/write-off` | POST | списання; **понад залишок не дозволено** | 201, 404, **409**, 422 |
| `/products/low-stock` | GET | низький запас | 200 |
| `/stock/operations` | GET | історія руху; query: `product_code`, `operation_type`, `limit` | 200 |
| `/stock/value` | GET | загальна вартість складу | 200 |
| `/stock/check` | POST | **асинхронна** паралельна перевірка залишків декількох товарів | 200, 422, 504 |

## Архітектура

```
HTTP client ─► FastAPI (api.py) ─► StockService (stock_service.py) ─► Repositories ─► SQLite
                 │   Pydantic schemas (schemas.py): validation + response models
                 │
                 └─ POST /stock/check ─► external_api.check_stock_levels()
                                           ├── asyncio.create_task(fetch_product(1))  ┐
                                           ├── asyncio.create_task(fetch_product(2))  ├─ Semaphore(5)
                                           ├── asyncio.create_task(fetch_product(3))  ┘
                                           ▼
                                     asyncio.wait_for(asyncio.gather(...), timeout=10)
                                     кожен запит: httpx.AsyncClient (timeout 3 s),
                                     retry 3 спроби з exponential backoff для 5xx/мережевих помилок
```

## Асинхронне завдання варіанта

`check_stock_levels()` паралельно перевіряє залишки декількох товарів, звертаючись до
`GET /products/{id}` через `httpx.AsyncClient`:

| Засіб | Де |
|---|---|
| `async def` / `await` | усі endpoints, `fetch_product()`, `check_stock_levels()` |
| `asyncio.Task` | `asyncio.create_task(...)` для кожного товару |
| `asyncio.gather` | `gather(*tasks, return_exceptions=True)` — помилка одного товару не зупиняє інші |
| timeout | `asyncio.wait_for(..., timeout)` для всієї операції (→ HTTP 504) + timeout HTTPX для кожного запиту |
| retry | `RetryPolicy(attempts=3, base_delay)`; exponential backoff; 404 не повторюється |
| `asyncio.Semaphore` | обмеження кількості одночасних запитів (rate limiting) |
| HTTPX | `httpx.AsyncClient`; у тестах — `httpx.MockTransport` та `httpx.ASGITransport` |

Приклад відповіді (реальний запуск uvicorn):

```json
{"checked": 3, "failed": 1, "low_stock": ["P-001"],
 "results": [
   {"product_id": 1, "code": "P-001", "quantity": 2, "is_low_stock": true, "error": null},
   {"product_id": 2, "code": "P-002", "quantity": 20, "is_low_stock": false, "error": null},
   {"product_id": 3, "code": null, "quantity": null, "is_low_stock": null, "error": "HTTP 404"}]}
```

## Обробка помилок

Доменні exceptions перетворюються на структуровані відповіді одним exception handler:

| Exception | HTTP |
|---|---|
| `ProductNotFoundError` | 404 |
| `DuplicateProductError`, `InsufficientStockError` | 409 |
| `InvalidQuantityError`, `DomainValidationError`, помилки Pydantic | 422 |

```json
{"error": "InsufficientStockError", "detail": "Cannot write off 4 item(s) of P-002: only 3 in stock"}
```

## Тести

- `tests/integration/test_api.py` (17): CRUD, валідація (422), 404, 409 для дубліката і списання понад залишок,
  query parameters, історія, вартість складу, `/stock/check`, асинхронний тест через `httpx.AsyncClient` + `ASGITransport`.
- `tests/unit/test_external_api.py` (5): retry після 503, відсутність retry для 404, retry мережевої помилки,
  Semaphore обмежує одночасні запити до 3, timeout усієї операції.

Завдання підвищеної складності: pagination, filtering, sorting, декілька query parameters,
custom exception handlers, dependency injection (`Depends`), паралельні HTTP requests,
exponential backoff, configurable timeout і retry count, rate limiting через Semaphore,
structured error responses, OpenAPI metadata (tags, responses), mock зовнішнього HTTP service
(`MockTransport`), lifecycle management HTTP client (`async with httpx.AsyncClient`).
