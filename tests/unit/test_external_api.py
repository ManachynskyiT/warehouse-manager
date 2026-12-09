"""Async HTTP client: retry, Semaphore and timeout with a mocked HTTP transport."""

import asyncio

import httpx
import pytest

from warehouse_manager.external_api import RetryPolicy, check_stock_levels

FAST_RETRY = RetryPolicy(attempts=3, base_delay=0.001)


def product(product_id: int, quantity: int = 10) -> dict[str, object]:
    return {
        "id": product_id,
        "code": f"P-{product_id:03d}",
        "quantity": quantity,
        "is_low_stock": quantity < 5,
    }


@pytest.mark.asyncio
async def test_retry_after_server_errors() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx.Response(503)
        return httpx.Response(200, json=product(1, 2))

    results = await check_stock_levels(
        "http://stock", [1], retry=FAST_RETRY, transport=httpx.MockTransport(handler)
    )
    assert calls == 3
    assert results == [{"product_id": 1, "code": "P-001", "quantity": 2, "is_low_stock": True}]


@pytest.mark.asyncio
async def test_not_found_is_not_retried() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404, json={"detail": "not found"})

    results = await check_stock_levels(
        "http://stock", [7], retry=FAST_RETRY, transport=httpx.MockTransport(handler)
    )
    assert calls == 1
    assert results == [{"product_id": 7, "error": "HTTP 404"}]


@pytest.mark.asyncio
async def test_network_error_is_retried_then_reported() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("connection refused", request=request)

    results = await check_stock_levels(
        "http://stock", [1], retry=FAST_RETRY, transport=httpx.MockTransport(handler)
    )
    assert calls == 3
    assert results[0]["error"] == "ConnectError"


@pytest.mark.asyncio
async def test_semaphore_limits_concurrency() -> None:
    active = 0
    max_active = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        product_id = int(request.url.path.rsplit("/", 1)[1])
        return httpx.Response(200, json=product(product_id))

    results = await check_stock_levels(
        "http://stock", list(range(1, 13)), concurrency=3, transport=httpx.MockTransport(handler)
    )
    assert len(results) == 12
    assert max_active == 3
    assert [r["product_id"] for r in results] == list(range(1, 13))  # order is preserved


@pytest.mark.asyncio
async def test_whole_batch_timeout() -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return httpx.Response(200, json=product(1))

    with pytest.raises(TimeoutError):
        await check_stock_levels(
            "http://stock", [1, 2], timeout=0.05, transport=httpx.MockTransport(slow)
        )
