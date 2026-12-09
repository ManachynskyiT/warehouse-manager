"""Integration tests of the persistence layer on a separate SQLite test database."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from warehouse_manager import dbapi
from warehouse_manager.database import create_db_engine
from warehouse_manager.db_demo import run_db_demo
from warehouse_manager.db_models import ProductModel, StockOperationModel
from warehouse_manager.exceptions import (
    DuplicateProductError,
    InsufficientStockError,
    InvalidQuantityError,
    ProductNotFoundError,
)
from warehouse_manager.stock_service import StockService

pytestmark = pytest.mark.integration

PROJECT_ROOT = Path(__file__).resolve().parents[2]


# ---------- CRUD ----------


def test_create_and_read(stock_service: StockService) -> None:
    created = stock_service.create_product("p-010", "Desk", 7200.0, 5, "furniture")
    assert created.id is not None
    assert stock_service.get_product(created.id).code == "P-010"
    assert stock_service.find("P-010").name == "Desk"


def test_update(stock_service: StockService) -> None:
    product = stock_service.change_price("P-001", 27000.0)
    stock_service.update_product(product.id, name="Laptop Pro", minimum_stock=2)
    stock_service.session.expire_all()  # re-read from the database
    reloaded = stock_service.find("P-001")
    assert (reloaded.name, reloaded.price, reloaded.minimum_stock) == ("Laptop Pro", 27000.0, 2)
    with pytest.raises(ValueError, match="cannot be updated"):
        stock_service.update_product(product.id, quantity=1000)


def test_delete_cascades_to_operations(stock_service: StockService, db_session: Session) -> None:
    stock_service.receive("P-002", 5)
    product_id = stock_service.find("P-002").id
    stock_service.delete_product(product_id)
    with pytest.raises(ProductNotFoundError):
        stock_service.get_product(product_id)
    operations = db_session.scalars(select(StockOperationModel)).all()
    assert operations == []


def test_duplicate_code_violates_unique_constraint(stock_service: StockService) -> None:
    with pytest.raises(DuplicateProductError):
        stock_service.create_product("P-001", "Another laptop", 1.0)
    assert stock_service.products.count() == 3  # the failed transaction was rolled back


def test_check_constraint_rejects_negative_quantity(db_session: Session) -> None:
    db_session.add(ProductModel(code="P-099", name="Bad", quantity=-1, price=1.0))
    with pytest.raises(IntegrityError, match="CHECK"):
        db_session.commit()
    db_session.rollback()


def test_foreign_key_is_enforced(db_session: Session) -> None:
    db_session.add(
        StockOperationModel(product_id=999, operation_type="incoming", quantity=1, quantity_after=1)
    )
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        db_session.commit()
    db_session.rollback()


# ---------- stock movements and transactions ----------


def test_incoming_updates_quantity_and_history(stock_service: StockService) -> None:
    operation = stock_service.receive("P-002", 10, note="delivery")
    assert stock_service.find("P-002").quantity == 13
    assert (operation.operation_type, operation.quantity_after) == ("incoming", 13)
    assert [op.note for op in stock_service.history("P-002")] == ["delivery"]


def test_write_off(stock_service: StockService) -> None:
    stock_service.write_off("P-003", 40)  # boundary: the whole stock
    assert stock_service.find("P-003").quantity == 0


def test_insufficient_stock_is_rolled_back(stock_service: StockService) -> None:
    with pytest.raises(InsufficientStockError):
        stock_service.write_off("P-002", 4)
    stock_service.session.expire_all()
    assert stock_service.find("P-002").quantity == 3
    assert stock_service.history() == []


def test_failure_after_update_rolls_back_whole_transaction(
    stock_service: StockService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UPDATE succeeds, INSERT fails -> neither change must remain (atomicity)."""

    def broken_add(operation: StockOperationModel) -> StockOperationModel:
        raise RuntimeError("INSERT failed")

    monkeypatch.setattr(stock_service.operations, "add", broken_add)
    with pytest.raises(RuntimeError):
        stock_service.receive("P-001", 5)
    stock_service.session.expire_all()
    assert stock_service.find("P-001").quantity == 12


def test_invalid_quantity_and_unknown_code(stock_service: StockService) -> None:
    with pytest.raises(InvalidQuantityError):
        stock_service.receive("P-001", 0)
    with pytest.raises(ProductNotFoundError):
        stock_service.write_off("P-404", 1)


# ---------- queries ----------


def test_warehouse_value_low_stock_and_group_by(stock_service: StockService) -> None:
    assert stock_service.warehouse_value() == pytest.approx(12 * 28500 + 3 * 650 + 40 * 199)
    assert [p.code for p in stock_service.low_stock()] == ["P-002"]
    assert stock_service.products.value_by_category() == {
        "accessories": (2, 9910.0),
        "electronics": (1, 342000.0),
    }


def test_filtering_sorting_and_pagination(stock_service: StockService) -> None:
    repository = stock_service.products
    assert [p.code for p in repository.list_all(category="accessories")] == ["P-002", "P-003"]
    assert [p.code for p in repository.list_all(sort_by="price", descending=True)] == [
        "P-001",
        "P-002",
        "P-003",
    ]
    assert [p.code for p in repository.list_all(limit=1, offset=1)] == ["P-002"]
    assert [p.code for p in stock_service.search("mouse")] == ["P-002"]
    with pytest.raises(ValueError):
        repository.list_all(sort_by="secret")


def test_history_filters_and_totals(stock_service: StockService) -> None:
    stock_service.receive("P-001", 3)
    stock_service.write_off("P-001", 1)
    stock_service.receive("P-002", 2)
    history = stock_service.operations.history(product_code="P-001", operation_type="incoming")
    assert [(op.product.code, op.quantity) for op in history] == [("P-001", 3)]
    assert stock_service.operations.totals_by_type() == {"incoming": 5, "write-off": 1}


def test_orm_model_converts_to_domain(stock_service: StockService) -> None:
    item = stock_service.find("P-002").to_domain()
    assert item.is_low_stock
    assert item.total_value.amount == pytest.approx(1950.0)


# ---------- DB-API ----------


def test_dbapi_parameterized_search_and_transaction(
    stock_service: StockService, db_engine: Engine
) -> None:
    path = db_engine.url.database
    assert path is not None
    connection = dbapi.connect(path)
    try:
        assert [row[0] for row in dbapi.search_products(connection, "usb")] == ["P-003"]
        assert dbapi.search_products(connection, "x' OR '1'='1") == []
        assert dbapi.write_off(connection, "P-003", 10) == 30
        with pytest.raises(InsufficientStockError):
            dbapi.write_off(connection, "P-002", 100)
        with pytest.raises(ProductNotFoundError):
            dbapi.write_off(connection, "P-404", 1)
        quantity = connection.execute("SELECT quantity FROM products WHERE code='P-002'")
        assert quantity.fetchone() == (3,)
    finally:
        connection.close()


# ---------- migrations and demo ----------


def test_alembic_migrations_upgrade_and_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.attributes["configure_logger"] = False

    command.upgrade(config, "head")
    engine = create_db_engine(url)
    columns = {column["name"] for column in inspect(engine).get_columns("products")}
    assert "minimum_stock" in columns
    assert set(inspect(engine).get_table_names()) >= {"products", "stock_operations"}

    command.downgrade(config, "0001")
    columns = {column["name"] for column in inspect(engine).get_columns("products")}
    assert "minimum_stock" not in columns
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0001"
    engine.dispose()


def test_db_demo_runs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_db_demo(f"sqlite:///{tmp_path / 'demo.db'}")
    output = capsys.readouterr().out
    assert "P-004 quantity after rollback: 4" in output
    assert "DB-API write-off 1 x P-003, new quantity: 39" in output
