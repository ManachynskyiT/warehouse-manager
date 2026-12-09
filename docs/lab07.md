# ЛР7. Робота з базами даних у Python

```bash
alembic upgrade head                       # створити/оновити схему БД (warehouse.db)
alembic current                            # поточна версія схеми
warehouse-manager db-demo                  # демонстрація: CRUD, транзакції, історія, DB-API
pytest -m integration -v                   # integration tests на окремій тестовій БД
```

URL бази даних береться зі змінної `DATABASE_URL` (за замовчуванням `sqlite:///warehouse.db`).

## Індивідуальне завдання (варіант 10 — система обліку складських запасів)

| Вимога варіанта | Реалізація |
|---|---|
| позиція: код, назва, кількість, ціна | таблиця `products` (`db_models.ProductModel`) |
| таблиці `products` і `stock_operations` | `db_models.py`, міграція `0001` |
| `ProductRepository`, `StockOperationRepository` | `repositories.py` |
| надходження, списання, пошук, загальна вартість, низький запас | `stock_service.StockService` |
| CRUD та історія руху товарів | `create_product`, `get_product`/`find`, `update_product`/`change_price`, `delete_product`; `history()` |
| параметризований пошук за кодом/назвою через DB-API | `dbapi.search_products()` (`?` placeholders) |
| транзакційні надходження/списання: UPDATE quantity + INSERT stock_operation | `StockService.receive()` / `write_off()` → `_transaction()` (commit/rollback) |
| заборона списання понад залишок + rollback | `InsufficientStockError` → `session.rollback()` |
| міграція: додати `minimum_stock` | `migrations/versions/0002_add_minimum_stock.py` (upgrade + downgrade) |
| integration tests: CRUD, incoming/write-off, insufficient stock rollback, warehouse value, low-stock query, history | `tests/integration/test_repositories.py` |

## Схема бази даних

```
products                                   stock_operations
──────────────────────────────             ─────────────────────────────────────────
id             INTEGER  PK                 id              INTEGER  PK
code           VARCHAR  UNIQUE  ◄────┐     product_id      INTEGER  FK → products.id ON DELETE CASCADE
name           VARCHAR               └──── operation_type  'incoming' | 'write-off'  (CHECK)
quantity       INTEGER  CHECK >= 0         quantity        INTEGER  CHECK > 0
price          NUMERIC  CHECK >= 0         quantity_after  INTEGER
category       VARCHAR                     note            VARCHAR  NULL
minimum_stock  INTEGER  CHECK >= 0  (0002) created_at      DATETIME
```

Зв'язок one-to-many: один товар має багато операцій руху (`ProductModel.operations`).

## Архітектура

```
db_demo / API ─► StockService (транзакції) ─► ProductRepository / StockOperationRepository ─► Session ─► SQLite
                                         └──► dbapi.py (sqlite3, DB-API, parameterized queries)
```

Repository не викликає `commit()` — лише `flush()`. Межі транзакції визначає service layer:
одна бізнес-операція = одна транзакція.

## Транзакція списання

```python
def write_off(self, code, quantity, note=None):
    validate_quantity(quantity)
    def work():
        product = self.products.get_by_code(code)
        product.quantity -= quantity                     # UPDATE products
        if product.quantity < 0:
            raise InsufficientStockError(...)
        return self.operations.add(StockOperationModel(...))   # INSERT stock_operations
    return self._transaction(work)                       # COMMIT або ROLLBACK
```

## ACID у проєкті

- **Atomicity** — `UPDATE quantity` і `INSERT stock_operation` виконуються в одній транзакції;
  при будь-якій помилці `rollback()` скасовує обидві зміни (тест
  `test_failure_after_update_rolls_back_whole_transaction`).
- **Consistency** — `CHECK (quantity >= 0)`, `CHECK (price >= 0)`, `UNIQUE (code)`, `FOREIGN KEY`,
  а також перевірки в коді не дозволяють перевести БД у некоректний стан.
- **Isolation** — кожен запит API/демо працює у власній сесії; SQLite серіалізує записи
  (блокування бази на час транзакції запису).
- **Durability** — після `commit()` дані записані у файл `warehouse.db` і зберігаються після
  перезапуску програми.

## Результат роботи `db-demo`

```
Seeded 5 products into sqlite:///warehouse.db
Rejected and rolled back: Cannot write off 100 item(s) of P-004: only 4 in stock
P-004 quantity after rollback: 4

Warehouse value (SQL SUM): 376610.00
Low stock: ['P-004']
Value by category (GROUP BY): {'accessories': (3, 52410.0), 'electronics': (2, 324200.0)}

History:
  #1 P-002 incoming    10 -> 13 (delivery #1)
  #2 P-001 write-off    2 -> 10 (damaged)

DB-API parameterized search 'cable': [('P-003', 'USB-C cable', 40, 199.0)]
DB-API search "x' OR '1'='1": []
DB-API write-off 1 x P-003, new quantity: 39
```

Спроба SQL injection `x' OR '1'='1` повертає порожній результат, бо значення передається як
параметр, а не підставляється в текст SQL.

## Міграції

```
$ alembic upgrade head
Running upgrade  -> 0001, create products and stock_operations tables
Running upgrade 0001 -> 0002, add minimum_stock to products
$ alembic current
0002 (head)
$ alembic check
No new upgrade operations detected.
```

`alembic check` підтверджує, що ORM-моделі та міграції узгоджені. Міграція `0002` має
`upgrade()` і `downgrade()`; для SQLite використано `batch_alter_table`.

## Integration tests (18)

CRUD (create/read/update/delete з каскадним видаленням операцій), UNIQUE, CHECK і FOREIGN KEY
constraints, надходження та історія, списання всього залишку, rollback при нестачі товару,
rollback при помилці після UPDATE, SUM/GROUP BY, low-stock query, фільтрація/сортування/пагінація,
DB-API (параметризований пошук, commit/rollback), міграції upgrade/downgrade, demo.
Кожен тест працює з окремою SQLite базою в `tmp_path`.

Завдання підвищеної складності: JOIN (історія за кодом товару), пагінація, сортування,
складні фільтри, UNIQUE і CHECK constraints, обробка `IntegrityError`, каскадне видалення,
міграція з upgrade і downgrade, SQLite foreign key enforcement, integration tests для
constraint і rollback, fixture для тестової БД, COUNT, SUM, GROUP BY.
