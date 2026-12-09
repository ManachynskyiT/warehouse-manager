"""Database engine, session factory and the declarative base of ORM models."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from warehouse_manager.config import Settings


class Base(DeclarativeBase):
    """Base class of all ORM models."""


def get_database_url() -> str:
    """DATABASE_URL from the environment / .env (read fresh on every call)."""
    return Settings().database_url


def create_db_engine(url: str | None = None, echo: bool = False) -> Engine:
    url = url or get_database_url()
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        # FastAPI may use the session from a worker thread.
        connect_args["check_same_thread"] = False
    engine = create_engine(url, echo=echo, connect_args=connect_args)
    if url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def _enable_sqlite_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
    """SQLite ignores FOREIGN KEY constraints unless this PRAGMA is enabled per connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def create_tables(engine: Engine) -> None:
    """Create all tables directly (used by tests and the demo; production uses Alembic)."""
    from warehouse_manager import db_models  # noqa: F401  (registers the models)

    Base.metadata.create_all(engine)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
