"""Lab 07 demo: python -m warehouse_manager.main db-demo [--database-url URL]"""

from sqlalchemy.engine import make_url

from warehouse_manager import dbapi
from warehouse_manager.database import create_db_engine, create_tables, make_session_factory
from warehouse_manager.exceptions import WarehouseError
from warehouse_manager.stock_service import StockService

SEED = [
    ("P-001", "Laptop Lenovo IdeaPad", 28500.0, 12, "electronics"),
    ("P-002", "Wireless mouse", 650.0, 3, "accessories"),
    ("P-003", "USB-C cable", 199.0, 40, "accessories"),
    ("P-004", "Monitor 27 inch", 9800.0, 4, "electronics"),
    ("P-005", "Mechanical keyboard", 2400.0, 15, "accessories"),
]


def run_db_demo(database_url: str) -> None:
    engine = create_db_engine(database_url)
    create_tables(engine)
    factory = make_session_factory(engine)

    with factory() as session:
        service = StockService(session)
        if service.products.count() == 0:
            for code, name, price, quantity, category in SEED:
                service.create_product(code, name, price, quantity, category)
            print(f"Seeded {len(SEED)} products into {engine.url}")

        service.receive("P-002", 10, note="delivery #1")
        service.write_off("P-001", 2, note="damaged")
        try:
            service.write_off("P-004", 100)
        except WarehouseError as error:
            print(f"Rejected and rolled back: {error}")
        print(f"P-004 quantity after rollback: {service.find('P-004').quantity}")

        print("\nProducts:")
        for product in service.products.list_all(sort_by="code"):
            print(
                f"  {product.code:7} {product.name:24} {product.quantity:>5} {product.price:>10.2f}"
            )
        print(f"\nWarehouse value (SQL SUM): {service.warehouse_value():.2f}")
        print("Low stock:", [p.code for p in service.low_stock()])
        print("Value by category (GROUP BY):", service.products.value_by_category())
        print("\nHistory:")
        for operation in service.history():
            print(
                f"  #{operation.id} {operation.product.code} {operation.operation_type:9} "
                f"{operation.quantity:>4} -> {operation.quantity_after} ({operation.note})"
            )

    url = make_url(database_url)
    if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
        connection = dbapi.connect(url.database)
        try:
            print(
                "\nDB-API parameterized search 'cable':", dbapi.search_products(connection, "cable")
            )
            injection = "x' OR '1'='1"
            print(f"DB-API search {injection!r}:", dbapi.search_products(connection, injection))
            print(
                "DB-API write-off 1 x P-003, new quantity:", dbapi.write_off(connection, "P-003", 1)
            )
        finally:
            connection.close()
    engine.dispose()
