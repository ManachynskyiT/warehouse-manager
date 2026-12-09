"""Plain Python DB-API (sqlite3) examples: parameterized queries and a manual transaction."""

import sqlite3
from pathlib import Path

from warehouse_manager.exceptions import InsufficientStockError, ProductNotFoundError

Row = tuple[str, str, int, float]


def connect(path: Path | str) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def search_products(connection: sqlite3.Connection, text: str) -> list[Row]:
    """Parameterized search by code or name.

    The value is passed separately from the SQL text (`?` placeholders), so input like
    "x' OR '1'='1" is treated as data and cannot change the query (no SQL injection).
    """
    pattern = f"%{text}%"
    cursor = connection.execute(
        """
        SELECT code, name, quantity, price
        FROM products
        WHERE code LIKE ? OR name LIKE ?
        ORDER BY code
        """,
        (pattern, pattern),
    )
    return [(str(c), str(n), int(q), float(p)) for c, n, q, p in cursor.fetchall()]


def write_off(connection: sqlite3.Connection, code: str, quantity: int) -> int:
    """Transaction with explicit COMMIT/ROLLBACK through DB-API. Returns the new quantity."""
    cursor = connection.cursor()
    try:
        cursor.execute("BEGIN")
        row = cursor.execute("SELECT id, quantity FROM products WHERE code = ?", (code,)).fetchone()
        if row is None:
            raise ProductNotFoundError(code)
        product_id, available = row
        if quantity > available:
            raise InsufficientStockError(code, quantity, available)
        cursor.execute(
            "UPDATE products SET quantity = quantity - ? WHERE id = ?", (quantity, product_id)
        )
        cursor.execute(
            """
            INSERT INTO stock_operations
                (product_id, operation_type, quantity, quantity_after, note, created_at)
            VALUES (?, 'write-off', ?, ?, 'DB-API', CURRENT_TIMESTAMP)
            """,
            (product_id, quantity, available - quantity),
        )
        connection.commit()
        return int(available - quantity)
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
