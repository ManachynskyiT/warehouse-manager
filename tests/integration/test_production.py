"""Lab 10: configuration from environment variables, secrets and the health endpoint."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from warehouse_manager import __version__
from warehouse_manager.api import create_app
from warehouse_manager.config import Settings
from warehouse_manager.database import get_database_url, make_session_factory

pytestmark = pytest.mark.integration


def test_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "sqlite:////data/prod.db")
    monkeypatch.setenv("LOG_LEVEL", "warning")
    monkeypatch.setenv("API_KEY", "s3cr3t")
    settings = Settings(_env_file=None)
    assert settings.environment == "production"
    assert settings.database_url == "sqlite:////data/prod.db"
    assert settings.log_level == "WARNING"
    assert settings.api_key is not None and settings.api_key.get_secret_value() == "s3cr3t"
    assert "s3cr3t" not in repr(settings)  # secrets are masked
    assert get_database_url() == "sqlite:////data/prod.db"


def test_app_env_alias_and_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ENVIRONMENT", "APP_ENV", "DATABASE_URL", "API_KEY", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    defaults = Settings(_env_file=None)
    assert (defaults.environment, defaults.database_url) == (
        "development",
        "sqlite:///warehouse.db",
    )
    assert defaults.api_key is None
    monkeypatch.setenv("APP_ENV", "test")
    assert Settings(_env_file=None).environment == "test"


def test_invalid_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "staging-42")
    with pytest.raises(ValueError):
        Settings(_env_file=None)


def test_env_file_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("LOG_LEVEL=DEBUG\nAPI_KEY=\n", encoding="utf-8")
    settings = Settings(_env_file=env_file)
    assert settings.log_level == "DEBUG"
    assert settings.api_key is None  # empty value means "no key"


def test_health_endpoint(db_engine: Engine) -> None:
    settings = Settings(_env_file=None, environment="production")
    app = create_app(make_session_factory(db_engine), settings=settings)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "environment": "production",
        "version": __version__,
        "database": "ok",
    }


def test_health_reports_unavailable_database() -> None:
    unbound = sessionmaker()  # no database engine at all
    app = create_app(unbound, settings=Settings(_env_file=None))
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] == "unavailable"


def test_write_endpoints_require_api_key_when_configured(db_engine: Engine) -> None:
    settings = Settings(_env_file=None, api_key="s3cr3t")
    app = create_app(make_session_factory(db_engine), settings=settings)
    product = {"code": "P-001", "name": "Laptop", "price": 100.0, "quantity": 1}
    with TestClient(app) as client:
        assert client.post("/products", json=product).status_code == 401
        wrong = client.post("/products", json=product, headers={"X-API-Key": "nope"})
        assert wrong.status_code == 401
        ok = client.post("/products", json=product, headers={"X-API-Key": "s3cr3t"})
        assert ok.status_code == 201
        assert client.get("/products").status_code == 200  # reading stays public
        assert client.post("/products/1/incoming", json={"quantity": 1}).status_code == 401
