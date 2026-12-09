# ЛР2. Структури даних та функціональна декомпозиція

Модуль: `src/warehouse_manager/data_processing/`
Запуск демонстрації: `python -m warehouse_manager.data_processing.main`
Benchmark: `python benchmarks/benchmark_lab02_search.py`

## Індивідуальне завдання (варіант 10 — складські запаси)

Дані позиції: код, назва, категорія, кількість, ціна.
Реалізовано: пошук за кодом (лінійний та через dict-index), групування за категорією,
вкладене групування (категорія → рівень запасу), загальна вартість складу, середня ціна,
позиція з найбільшою вартістю, фільтрація низьких залишків, сортування, статистика за
категоріями, історія останніх операцій надходження/списання.

## Використані структури даних

| Структура | Де використано | Чому |
|---|---|---|
| `list` | `products` — набір записів | впорядкована змінювана колекція, порядок надходження |
| `tuple` | `CATEGORIES`, `price_range()` → `(min, max)`, записи історії `(operation, code, qty)` | незмінна група значень |
| `set` | `get_categories()` | унікальні значення, перевірка належності O(1) |
| `dict` | кожен запис, `create_index()` — індекс за кодом | доступ за ключем O(1) |
| `Counter` | `count_by_category()` | підрахунок позицій у категоріях |
| `defaultdict` | `group_by_category()`, `group_nested()` | групування без перевірки наявності ключа |
| `deque(maxlen=5)` | `processors.history` | історія останніх 5 операцій, O(1) додавання |

## Функціональні засоби

| Вимога | Реалізація |
|---|---|
| list comprehension | `filter_items()`, `filter_by()` |
| set comprehension | `get_categories()` |
| dict comprehension | `create_index()`, `value_by_category()` |
| generator expression | `calculate_total_value()`, `count_by_category()` |
| `*args` | `total_quantity(*records)`, `pipeline(*stages)` |
| `**kwargs` | `filter_by(records, **criteria)`, `create_record(**fields)` |
| `lambda` | ключі сортування, `find_most_valuable()`, стадії `pipeline()` |
| closure | `create_low_stock_filter(threshold)`, `create_price_range_filter((min, max))`, `pipeline()` |
| decorator | `@measure_time` |
| parameterized decorator | `@log_call(prefix="SUMMARY")` |

Завдання підвищеної складності: універсальний filter (`filter_items`), універсальне
сортування (`sort_items`), параметризований decorator, closure для filters, вкладене
групування, статистика через `Counter`, `deque` для історії операцій, benchmark
list vs dict/set, export summary (`build_summary` → JSON), pipeline processing.

## Аналіз складності

| Операція | Код | Складність |
|---|---|---|
| Пошук у list за кодом | `find_linear()` | O(n) |
| Побудова dict-index | `create_index()` | O(n) |
| Пошук у dict-index | `index.get(code)` | O(1) у середньому |
| Перевірка категорії у set | `category in categories` | O(1) у середньому |
| Сортування | `sorted(records, key=...)` | O(n log n) |
| Групування | `group_by_category()` | O(n) |
| Загальна вартість | `calculate_total_value()` | O(n) |

## Експериментальна частина: list search vs dict search

Середній час одного пошуку (1000 пошуків випадкових кодів), Python 3.14, Windows 11:

| Кількість records | list search, ms | dict search, ms | set membership, ms | побудова index, ms |
|---|---|---|---|---|
| 1 000 | 0.02254 | 0.000091 | 0.000052 | 0.095 |
| 10 000 | 0.15767 | 0.000226 | 0.000104 | 0.770 |
| 100 000 | 1.82362 | 0.000501 | 0.000165 | 15.147 |

## Висновок

Час лінійного пошуку зростає приблизно пропорційно кількості записів (×10 записів →
≈×8–11 часу), що відповідає O(n). Час пошуку в dict та set практично не залежить від
розміру даних, що відповідає O(1) у середньому. Побудова індексу коштує O(n), але
окуповується вже після кількох десятків пошуків, тому для частого пошуку за кодом товару
доцільно тримати dict-index.
