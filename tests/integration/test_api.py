"""API tests: FastAPI app on a separate SQLite test database."""

from collections.abc import Iterator

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from warehouse_manager.api import create_app
from warehouse_manager.database import make_session_factory

pytestmark = pytest.mark.integration

LAPTOP = {
    "code": "P-001",
    "name": "Laptop",
    "price": 28500.0,
    "quantity": 12,
    "category": "electronics",
}
MOUSE = {
    "code": "P-002",
    "name": "Wireless mouse",
    "price": 650.0,
    "quantity": 3,
    "category": "accessories",
}
CABLE = {
    "code": "P-003",
    "name": "USB-C cable",
    "price": 199.0,
    "quantity": 40,
    "category": "accessories",
}


@pytest.fixture
def app(db_engine: Engine) -> FastAPI:
    application = create_app(
        session_factory=make_session_factory(db_engine), self_url="http://test"
    )
    # Internal HTTP calls of /stock/check are routed back into the same app in-process.
    application.state.http_transport = httpx.ASGITransport(app=application)
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        for payload in (LAPTOP, MOUSE, CABLE):
            assert test_client.post("/products", json=payload).status_code == 201
        yield test_client


def test_root(client: TestClient) -> None:
    assert client.get("/").json()["service"] == "warehouse-manager"


def test_create_product_returns_201_and_body(client: TestClient) -> None:
    response = client.post("/products", json={"code": "p-010", "name": "Desk", "price": 7200})
    assert response.status_code == 201
    body = response.json()
    assert (body["code"], body["quantity"], body["minimum_stock"]) == ("P-010", 0, 5)
    assert body["is_low_stock"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"code": "bad", "name": "Desk", "price": 1},
        {"code": "P-010", "name": "Desk", "price": -1},
        {"code": "P-010", "name": "   ", "price": 1},
        {"code": "P-010", "name": "Desk", "price": 1, "quantity": -5},
        {"code": "P-010", "price": 1},
    ],
)
def test_create_product_validation_returns_422(
    client: TestClient, payload: dict[str, object]
) -> None:
    assert client.post("/products", json=payload).status_code == 422


def test_duplicate_code_returns_409(client: TestClient) -> None:
    response = client.post("/products", json=LAPTOP)
    assert response.status_code == 409
    assert response.json()["error"] == "DuplicateProductError"


def test_get_product_and_404(client: TestClient) -> None:
    assert client.get("/products/1").json()["code"] == "P-001"
    response = client.get("/products/999")
    assert response.status_code == 404
    assert response.json() == {"error": "ProductNotFoundError", "detail": "Product '999' not found"}


def test_list_with_query_parameters(client: TestClient) -> None:
    codes = lambda response: [p["code"] for p in response.json()]  # noqa: E731
    assert codes(client.get("/products")) == ["P-001", "P-002", "P-003"]
    assert codes(client.get("/products", params={"category": "accessories"})) == ["P-002", "P-003"]
    assert codes(client.get("/products", params={"sort_by": "price", "descending": True})) == [
        "P-001",
        "P-002",
        "P-003",
    ]
    assert codes(client.get("/products", params={"limit": 1, "offset": 2})) == ["P-003"]
    assert codes(client.get("/products", params={"search": "cable"})) == ["P-003"]
    assert client.get("/products", params={"limit": 0}).status_code == 422
    assert client.get("/products", params={"sort_by": "password"}).status_code == 422


def test_patch_changes_price(client: TestClient) -> None:
    response = client.patch("/products/2", json={"price": 700.0})
    assert response.status_code == 200
    assert response.json()["price"] == 700.0
    assert client.patch("/products/2", json={}).status_code == 422
    assert client.patch("/products/2", json={"quantity": 100}).status_code == 422


def test_delete_returns_204(client: TestClient) -> None:
    assert client.delete("/products/3").status_code == 204
    assert client.get("/products/3").status_code == 404
    assert client.delete("/products/3").status_code == 404


def test_incoming_and_write_off(client: TestClient) -> None:
    incoming = client.post("/products/2/incoming", json={"quantity": 10, "note": "delivery"})
    assert incoming.status_code == 201
    assert incoming.json()["quantity_after"] == 13
    write_off = client.post("/products/2/write-off", json={"quantity": 13})
    assert write_off.status_code == 201
    assert client.get("/products/2").json()["quantity"] == 0


def test_write_off_over_stock_returns_409_and_keeps_quantity(client: TestClient) -> None:
    response = client.post("/products/2/write-off", json={"quantity": 4})
    assert response.status_code == 409
    assert response.json()["error"] == "InsufficientStockError"
    assert client.get("/products/2").json()["quantity"] == 3
    assert client.post("/products/2/write-off", json={"quantity": 0}).status_code == 422


def test_low_stock_value_and_history(client: TestClient) -> None:
    assert [p["code"] for p in client.get("/products/low-stock").json()] == ["P-002"]
    client.post("/products/1/write-off", json={"quantity": 2})
    client.post("/products/3/incoming", json={"quantity": 5})
    value = client.get("/stock/value").json()
    assert value == {
        "total_value": 10 * 28500 + 3 * 650 + 45 * 199,
        "currency": "UAH",
        "positions": 3,
        "low_stock_positions": 1,
    }
    history = client.get("/stock/operations", params={"operation_type": "incoming"}).json()
    assert [(op["product_id"], op["quantity"]) for op in history] == [(3, 5)]
    assert len(client.get("/stock/operations").json()) == 2


def test_concurrent_stock_check(client: TestClient) -> None:
    response = client.post("/stock/check", json={"product_ids": [1, 2, 3, 999]})
    assert response.status_code == 200
    report = response.json()
    assert (report["checked"], report["failed"]) == (4, 1)
    assert report["low_stock"] == ["P-002"]
    assert report["results"][3] == {
        "product_id": 999,
        "code": None,
        "quantity": None,
        "is_low_stock": None,
        "error": "HTTP 404",
    }
    assert client.post("/stock/check", json={"product_ids": []}).status_code == 422


@pytest.mark.asyncio
async def test_api_with_async_httpx_client(app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/products", json=LAPTOP)
        assert created.status_code == 201
        response = await client.post("/products/1/incoming", json={"quantity": 3})
    assert response.status_code == 201
    assert response.json()["quantity_after"] == 15
