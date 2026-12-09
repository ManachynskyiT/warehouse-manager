# ЛР10. Production Python: Docker, CI/CD та захист проєкту

## Індивідуальне завдання (варіант 10 — система обліку складських запасів)

| Вимога варіанта | Реалізація |
|---|---|
| продовжити проєкт Lab_01: код, назва, кількість, ціна | той самий репозиторій і пакет з ЛР1 (`src/warehouse_manager`) |
| надходження, списання, пошук, загальна вартість, низькі залишки, історія руху, заборона надмірного списання | `StockService` (ЛР7) + REST API (ЛР8) |
| production package/module `warehouse-manager` / `warehouse_manager` | `pyproject.toml` → `name = "warehouse-manager"`, пакет `warehouse_manager`, версія `1.0.0` |
| REST API з ЛР8 + `GET /health` | `api.py`; документація API — у README |
| persistence layer і БД з ЛР7, оптимізації з ЛР9 | SQLite + SQLAlchemy + Alembic; NumPy-статистика та кеш (`analytics.py`, `parallel.py`) |
| configuration через environment variables | `config.Settings` (pydantic-settings): `DATABASE_URL`, `ENVIRONMENT`/`APP_ENV`, `LOG_LEVEL`, `STOCK_API_URL`, `API_KEY` |
| secrets не зберігаються в коді, README, Dockerfile або Git | `API_KEY` — `SecretStr`, лише з оточення/`.env`; `.env` у `.gitignore` і `.dockerignore`; є `.env.example` |
| pyproject metadata, wheel і sdist; встановлення wheel у чистому venv | `python -m build`; перевірка в CI job `build` і локально (нижче) |
| Dockerfile і .dockerignore, image, container, persistent volume для SQLite | multi-stage `Dockerfile`, volume `/app/data`, non-root user, `HEALTHCHECK` |
| GitHub Actions: ruff check, format check, mypy, pytest, package build, docker build | `.github/workflows/ci.yml` |
| README: система, installation, configuration, local/Docker run, API, tests, CI/CD, демонстрація | [README.md](../README.md) |

## Packaging

```bash
python -m pip install build
python -m build
```

Результат:

```
dist/
├── warehouse_manager-1.0.0-py3-none-any.whl
└── warehouse_manager-1.0.0.tar.gz
```

Перевірка wheel у чистому virtual environment:

```bash
python -m venv test_env
test_env\Scripts\pip install dist\warehouse_manager-1.0.0-py3-none-any.whl
test_env\Scripts\warehouse-manager --help
```

## Configuration

| Змінна | За замовчуванням | Опис |
|---|---|---|
| `APP_NAME` | `Warehouse Manager` | назва сервісу (заголовок OpenAPI) |
| `ENVIRONMENT` (або `APP_ENV`) | `development` | `development` / `test` / `production` |
| `DATABASE_URL` | `sqlite:///warehouse.db` | URL бази даних (у Docker — `sqlite:////app/data/warehouse.db`) |
| `LOG_LEVEL` | `INFO` | рівень логування |
| `STOCK_API_URL` | `http://127.0.0.1:8000` | базовий URL для `POST /stock/check` |
| `API_KEY` | не задано | **secret**: якщо задано, POST/PATCH/DELETE вимагають заголовок `X-API-Key` |

Значення читаються зі змінних середовища або з файлу `.env` (не комітиться). Шаблон — `.env.example`.
`API_KEY` має тип `SecretStr`: у `repr()` і логах він показується як `**********`.

## Docker

```bash
docker build -t warehouse-manager:1.0 .
docker run --rm -p 8000:8000 \
    -e ENVIRONMENT=production -e LOG_LEVEL=INFO \
    -v warehouse-data:/app/data \
    warehouse-manager:1.0
curl http://localhost:8000/health
# {"status":"ok","environment":"production","version":"1.0.0","database":"ok"}
```

Особливості `Dockerfile`:

- **multi-stage build**: stage `builder` збирає wheel, stage `runtime` встановлює лише wheel (без вихідних файлів і build-інструментів);
- **non-root user** `appuser`;
- **persistent volume** `/app/data` для SQLite;
- під час старту виконується `alembic upgrade head`, потім `uvicorn`;
- `HEALTHCHECK` звертається до `GET /health`;
- configuration передається через `ENV` / `-e`, secrets у образ не потрапляють (`.env` у `.dockerignore`).

## CI/CD (GitHub Actions)

`.github/workflows/ci.yml` запускається на кожен push у `main`, на теги `v*` і на pull request:

| Job | Кроки |
|---|---|
| `quality` (Python 3.11, 3.12, 3.13) | `ruff check .` → `ruff format --check .` → `mypy src` → `pytest --cov` (поріг coverage 80%) |
| `build` | `python -m build` → `ls dist` → встановлення wheel у чистий venv → `warehouse-manager --help` → upload artifact |
| `docker` | `docker build` → `docker run` з volume → перевірка `GET /health` → створення товару через API → `/products/low-stock` |

## Production checklist

- [x] tests pass
- [x] lint passes (`ruff check`, `ruff format --check`)
- [x] type checking passes (`mypy --strict`)
- [x] wheel builds, sdist builds, wheel installs into a clean venv
- [x] Docker image builds, container starts, `/health` returns 200 (перевіряється в CI)
- [x] API works
- [x] `.env` is ignored, `.env.example` exists, no secrets in Git
- [x] README updated
- [x] CI pipeline green
- [x] version `1.0.0`, release tag `v1.0.0`

## Сценарій демонстрації на захисті

1. `git log --oneline --graph` — історія від ЛР1 до ЛР10, теги `lab-01` … `lab-10`, `v1.0.0`.
2. `pytest -v` і `pytest --cov=warehouse_manager --cov-branch` — усі тести, coverage.
3. `ruff check .`, `mypy src` — якість коду.
4. `python -m build` → встановлення wheel у чистий venv → `warehouse-manager --help`.
5. `docker build` / `docker run` → `curl /health`.
6. Swagger UI `http://localhost:8000/docs`: створити товар, надходження, списання понад залишок (409),
   `GET /products/low-stock`, `GET /stock/value`, `GET /stock/operations`, `POST /stock/check`.
7. Змінити `LOG_LEVEL`/`ENVIRONMENT` через змінні середовища без зміни коду; показати, що з `API_KEY`
   запис без заголовка повертає 401.
8. GitHub Actions — зелений pipeline.
