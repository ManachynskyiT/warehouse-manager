# ЛР3. Ітератори, генератори та потокова обробка даних

Модуль: `src/warehouse_manager/streaming/`
Демонстрація: `python -m warehouse_manager.streaming.main` (дані `data/input.csv`, `data/movements.csv`)
Експеримент: `python benchmarks/benchmark_lab03_eager_lazy.py`

## Індивідуальне завдання (варіант 10 — потокова обробка складських запасів)

Вхідний формат: `code,name,quantity,price,category`; журнал руху: `code,operation,quantity`.

| Вимога варіанта | Реалізація |
|---|---|
| streaming validation кількості та ціни | `parsers.validate_records()` |
| обробка надходжень і списань у потоці | `pipeline.read_movements()` → `aggregate_movements()` → `apply_movements()` |
| пошук позиції за кодом | `filters.find_by_code()` — lazy, з early termination |
| streaming обчислення загальної вартості складу | `analytics.summarize()` — один прохід, O(1) пам'яті |
| lazy filter товарів із низьким запасом | `filters.filter_low_stock()` — generator expression |
| визначення min/max price | `analytics.summarize()` |
| batch processing | `pipeline.batched()`, `iterators.BatchIterator` |
| підрахунок valid/invalid records | `parsers.PipelineStats` |

## Схема pipeline

```
input.csv ─► read_lines() ─► clean_lines() ─► parse_lines() ─► validate_records() ─┐
                (yield from)     (yield)          (yield)          (yield, stats)      │
movements.csv ─► read_movements() ─► aggregate_movements() ─► apply_movements() ◄─────┘
                                                                     │
                       ┌─────────────────────┬───────────────────────┼──────────────────┐
                       ▼                     ▼                       ▼                  ▼
              filter_low_stock()      find_by_code()           summarize()          batched()
              (generator expr.)     (early termination)   (aggregation stage)   (batch processing)
                       │
                       ▼
               export_stream() ─► output/low_stock.csv
```

## Використані засоби

- iterable/iterator protocol: `CodeRange` (iterable) + `CodeRangeIterator` (iterator), `BatchIterator`.
- generator functions з `yield`: `read_lines`, `clean_lines`, `parse_lines`, `validate_records`,
  `read_movements`, `apply_movements`, `batched`, `infinite_codes`, `flatten` та ін.
- `yield from`: `read_lines()` та рекурсивний `flatten()`.
- generator expressions: `filter_low_stock()`, `find_by_code()`, `running_total_value()`.
- itertools: `islice`, `chain`, `count`, `accumulate`, `groupby`, `pairwise`.
- infinite generator + `islice`: `infinite_codes()`.
- streaming export у новий файл: `export_stream()`.

## Експериментальна частина

Python 3.14, Windows 11. Завдання — отримати всі позиції з низьким запасом (`quantity < 5`).

| Records | Eager time, s | Lazy time, s | Eager peak memory, MB | Lazy peak memory, MB | Eager first result, s | Lazy first result, s |
|---|---|---|---|---|---|---|
| 10 000 | 0.030 | 0.028 | 6.27 | 0.16 | 0.0299 | 0.00044 |
| 100 000 | 0.302 | 0.260 | 62.85 | 0.40 | 0.3538 | 0.00048 |
| 500 000 | 2.091 | 1.372 | 315.77 | 1.41 | 2.3500 | 0.00052 |

Early termination (пошук `P-0000100` серед 500 000 записів): eager — 1.6888 s, lazy — 0.0013 s.

## Висновок

- **Пам'ять.** Eager-версія тримає в пам'яті всі рядки та всі записи, тому пікова пам'ять
  зростає лінійно (6 → 63 → 316 MB). Lazy-версія обробляє по одному запису, і пам'ять майже
  не залежить від розміру файлу (0.16 → 1.4 MB, зростає лише список результату).
- **Загальний час.** Тут lazy-версія виявилась трохи швидшою, бо не створює проміжних
  списків. Але «генератор завжди швидший» — неправильний висновок: генератори мають
  накладні витрати на кожен `next()`, і для невеликих даних різниця незначна.
- **Time to first result.** Lazy-версія повертає перший результат майже миттєво
  (≈0.5 ms), незалежно від розміру файлу; eager — лише після обробки всього файлу.
- **Early termination.** Lazy-пошук зупиняється, щойно знаходить код, тому працює у
  ≈1000 разів швидше за eager-версію.
- **Недоліки lazy.** Генератор можна пройти лише один раз (для повторного використання
  потрібно створити pipeline заново або зберегти дані), складніше налагоджувати, немає
  `len()` та доступу за індексом.
