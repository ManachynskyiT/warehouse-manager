# ЛР4. Професійне ООП та система типів Python

Демонстрація: `python -m warehouse_manager.main`
Перевірка типів: `mypy src` (режим `strict = true` у `pyproject.toml`)

## Індивідуальне завдання (варіант 10 — система обліку складських запасів)

| Вимога варіанта | Реалізація |
|---|---|
| Domain objects `Product`, `WarehouseItem`, `Warehouse`, `Supplier`, `StockOperation` | `models.py` |
| receipt | `InventoryService.receive()` → `ReceiptOperation` |
| write-off | `InventoryService.write_off()` → `WriteOffOperation`; понад залишок — `InsufficientStockError` |
| пошук товару за кодом | `InventoryService.get()/find()`, `Warehouse.__getitem__` |
| загальна вартість складу | `InventoryService.total_value()`, `Warehouse.total_value()` → `Money` |
| low-stock rule | Protocol `LowStockRule`; стратегії `MinimumStockRule`, `ThresholdRule` |
| repository | `AbstractRepository[K, T]`, `InMemoryRepository[K, T]`, `InMemoryWarehouseRepository` |
| reorder policy | Protocol `ReorderPolicy`; `RefillToLevelPolicy`; `ReorderService` |
| report service | `ReportService.build_report()` → `StockReport` (TypedDict) |

## Class diagram

```mermaid
classDiagram
    class Money {<<frozen value object>> amount; currency; __add__(); __mul__(); __lt__()}
    class ProductCode {<<frozen value object>> value}
    class Product {code: ProductCode; name; price: Money; category}
    class WarehouseItem {product: Product; quantity; minimum_stock; total_value; is_low_stock; receive(); write_off()}
    class Warehouse {__getitem__(); __contains__(); __iter__(); __len__(); total_value()}
    class Supplier {<<frozen>> name; email; lead_time_days}
    class StockOperation {<<abstract>> product_code; quantity; apply(); signed_quantity}
    class ReceiptOperation
    class WriteOffOperation
    class AbstractRepository~K,T~ {<<abstract>>}
    class InMemoryRepository~K,T~
    class InventoryService
    class ReorderService
    class ReportService
    class LowStockRule {<<Protocol>>}
    class ReorderPolicy {<<Protocol>>}
    class SupplierGateway {<<Protocol>>}
    class Notifier {<<Protocol>>}

    Product *-- ProductCode
    Product *-- Money
    WarehouseItem *-- Product
    Warehouse o-- WarehouseItem
    StockOperation <|-- ReceiptOperation
    StockOperation <|-- WriteOffOperation
    AbstractRepository <|-- InMemoryRepository
    InventoryService --> AbstractRepository
    InventoryService --> LowStockRule
    ReorderService --> InventoryService
    ReorderService --> SupplierGateway
    ReorderService --> Notifier
    ReorderService --> ReorderPolicy
    ReportService --> InventoryService
```

## Відповідність вимогам

| Вимога | Де |
|---|---|
| ≥ 5 domain classes | `Product`, `WarehouseItem`, `Warehouse`, `Supplier`, `StockOperation` (+ 2 підкласи) |
| ≥ 2 dataclass | `Product`, `WarehouseItem`, `Supplier`, `StockOperation`, … |
| frozen value object | `Money`, `ProductCode`, `Supplier` |
| property | `WarehouseItem.total_value`, `is_low_stock`, `code`; `StockOperation.signed_quantity` |
| inheritance | `StockOperation` → `ReceiptOperation`, `WriteOffOperation`; `ReportWriter` → `CsvReportWriter` |
| composition | `WarehouseItem` має `Product`; `Product` має `Money` і `ProductCode`; `ComposedReportWriter` має `RowFormatter` |
| ABC | `StockOperation`, `AbstractRepository`, `ReportWriter` |
| Protocol | `LowStockRule`, `ReorderPolicy`, `SupplierGateway`, `Notifier`, `RowFormatter` |
| ≥ 3 dunder methods | `Money.__add__/__mul__/__rmul__/__lt__/__str__`; `Warehouse.__getitem__/__contains__/__iter__/__len__/__repr__` |
| dependency injection | `InventoryService(repository, low_stock_rule)`, `ReorderService(...)`, контейнер `bootstrap.build_container()` |
| TypeVar | `K = TypeVar("K", bound=Hashable)`, `T = TypeVar("T")` у `repositories.py` |
| generic class | `AbstractRepository[K, T]`, `InMemoryRepository[K, T]` |
| TypedDict | `ProductPayload` (з `NotRequired`), `StockReport` у `dto.py` |
| service layer | `services.py` |
| type checker | mypy, `strict = true` |

Завдання підвищеної складності: parameterized generic repository, bound TypeVar,
`runtime_checkable` Protocol (`SupplierGateway`, `Notifier`), custom collection class
(`Warehouse` з `__getitem__`, `__iter__`, `__contains__`), arithmetic dunder (`Money.__add__`,
`__mul__`), `total_ordering`, strategy pattern (`LowStockRule`, `ReorderPolicy`), repository
abstraction, immutable value objects, custom exception hierarchy, interface segregation через
декілька маленьких Protocols, ручний DI container (`bootstrap.py`).

## SOLID

- **S** — `InventoryService` відповідає лише за стан запасів, `ReorderService` — за замовлення,
  `ReportService` — за звіти; форматування таблиці винесено в `reporting.py`.
- **O** — нове правило низького запасу або нова політика дозамовлення — це новий клас,
  який реалізує Protocol; код сервісів не змінюється.
- **L** — `ReceiptOperation` і `WriteOffOperation` можна підставити всюди, де очікується
  `StockOperation` (`InventoryService._apply()` працює з будь-якою операцією).
- **I** — замість одного великого інтерфейсу є маленькі Protocols: `LowStockRule`,
  `ReorderPolicy`, `SupplierGateway`, `Notifier`.
- **D** — сервіси залежать від абстракцій (`AbstractRepository`, Protocols), а конкретні
  класи обираються в одному місці — `bootstrap.build_container()`.

## Обов'язковий type-checking experiment (mypy)

Навмисно внесені помилки:

```python
# Error 1
customer_id: int = "1"


# Error 2
def total() -> int:
    return "100"


# Error 3
repository: InMemoryRepository[str, WarehouseItem] = InMemoryRepository(key_of=lambda i: i.code)
repository.add(Supplier(name="ACME", email="a@acme.example"))
```

Результат `mypy --strict`:

```
type_errors.py:6: error: Incompatible types in assignment (expression has type "str", variable has type "int")  [assignment]
type_errors.py:11: error: Incompatible return value type (got "str", expected "int")  [return-value]
type_errors.py:16: error: Argument 1 to "add" of "InMemoryRepository" has incompatible type "Supplier"; expected "WarehouseItem"  [arg-type]
Found 3 errors in 1 file (checked 1 source file)
```

Виправлення: `customer_id: int = 1`; `return 100`; у репозиторій додається лише `WarehouseItem`.
Після виправлення: `mypy src` → `Success: no issues found in 27 source files`.

Третя помилка показує цінність `Generic[K, T]`: Python під час виконання не перевіряє тип,
і `Supplier` потрапив би в репозиторій товарів, а помилка проявилась би значно пізніше.
mypy знаходить її ще до запуску.

## Експериментальна частина: створення залежності vs dependency injection

| Критерій | A: сервіс сам створює `DemoSupplierGateway()` | B: gateway передається в конструктор |
|---|---|---|
| Тестування | потрібно патчити модуль, складно підмінити | у тесті передається fake/Mock |
| Заміна реалізації | потрібно змінювати код сервісу | достатньо передати інший об'єкт |
| DIP | порушено: залежність від конкретного класу | дотримано: залежність від Protocol |
| Coupling | високий | низький |

Варіант B легше тестувати й замінювати; composition з абстракцією знижує coupling, бо сервіс
знає лише контракт (`place_order()`), а не конкретний клас.

## Inheritance vs composition (`reporting.py`)

| Критерій | Inheritance (`ReportWriter` → `CsvReportWriter`) | Composition (`ComposedReportWriter` + `RowFormatter`) |
|---|---|---|
| Coupling | підклас залежить від деталей базового класу (template method) | writer знає лише контракт formatter |
| Extensibility | новий формат = новий підклас | новий формат = новий formatter, можна змінити під час виконання |
| Testability | тестується вся ієрархія разом | formatter і writer тестуються окремо |
| Reuse | formatter не можна використати без writer | formatter можна використати будь-де |

Наслідування виправдане для `StockOperation`, бо надходження та списання справді є
різновидами операції руху товару («is-a»). Для форматування звітів гнучкішою є композиція.
