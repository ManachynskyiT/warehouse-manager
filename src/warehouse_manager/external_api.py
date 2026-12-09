"""Asynchronous HTTP client: concurrent stock checks with Task/gather, Semaphore, timeout, retry."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {500, 502, 503, 504}


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    base_delay: float = 0.1  # exponential backoff: 0.1, 0.2, 0.4 ...

    def delay(self, attempt: int) -> float:
        return float(self.base_delay * 2**attempt)


async def fetch_product(
    client: httpx.AsyncClient,
    product_id: int,
    semaphore: asyncio.Semaphore,
    retry: RetryPolicy = RetryPolicy(),
) -> dict[str, Any]:
    """GET /products/{id} with retry for network errors and 5xx responses.

    The semaphore limits how many requests run at the same time (rate limiting).
    A 404 is not retried: repeating it cannot change the answer.
    """
    async with semaphore:
        for attempt in range(retry.attempts):
            try:
                response = await client.get(f"/products/{product_id}")
                if response.status_code in RETRYABLE_STATUS:
                    raise httpx.HTTPStatusError(
                        f"server error {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                data: dict[str, Any] = response.json()
                return data
            except (httpx.TransportError, httpx.HTTPStatusError) as error:
                is_last = attempt == retry.attempts - 1
                retryable = not isinstance(error, httpx.HTTPStatusError) or (
                    error.response.status_code in RETRYABLE_STATUS
                )
                if is_last or not retryable:
                    raise
                logger.info("retry %s for product %s: %s", attempt + 1, product_id, error)
                await asyncio.sleep(retry.delay(attempt))
    raise RuntimeError("unreachable")  # pragma: no cover


async def check_stock_levels(
    base_url: str,
    product_ids: list[int],
    concurrency: int = 5,
    timeout: float = 10.0,
    request_timeout: float = 3.0,
    retry: RetryPolicy = RetryPolicy(),
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Check stock of many products concurrently.

    Every product is fetched in its own asyncio.Task; asyncio.gather waits for all of them.
    The whole batch is limited by `timeout` (asyncio.wait_for), every request by
    `request_timeout` (HTTPX timeout).
    """
    semaphore = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(
        base_url=base_url, timeout=request_timeout, transport=transport
    ) as client:
        tasks = [
            asyncio.create_task(fetch_product(client, product_id, semaphore, retry))
            for product_id in product_ids
        ]
        try:
            outcomes = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True), timeout=timeout
            )
        except TimeoutError:
            for task in tasks:
                task.cancel()
            raise

    results: list[dict[str, Any]] = []
    for product_id, outcome in zip(product_ids, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            results.append({"product_id": product_id, "error": _describe(outcome)})
        else:
            results.append(
                {
                    "product_id": product_id,
                    "code": outcome["code"],
                    "quantity": outcome["quantity"],
                    "is_low_stock": outcome["is_low_stock"],
                }
            )
    return results


def _describe(error: BaseException) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    if isinstance(error, httpx.TimeoutException):
        return "timeout"
    return type(error).__name__
