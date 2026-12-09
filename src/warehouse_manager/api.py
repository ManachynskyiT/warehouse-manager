"""FastAPI REST API of the warehouse.

Run: uvicorn warehouse_manager.api:app --reload    (docs: http://127.0.0.1:8000/docs)
"""

import logging
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from warehouse_manager import __version__
from warehouse_manager.config import Settings, get_settings
from warehouse_manager.database import (
    create_db_engine,
    create_tables,
    make_session_factory,
)
from warehouse_manager.db_models import ProductModel
from warehouse_manager.exceptions import (
    DomainValidationError,
    DuplicateProductError,
    InsufficientStockError,
    InvalidQuantityError,
    ProductNotFoundError,
    WarehouseError,
)
from warehouse_manager.external_api import RetryPolicy, check_stock_levels
from warehouse_manager.logging_config import configure_logging
from warehouse_manager.schemas import (
    ErrorResponse,
    OperationRead,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    StockCheckReport,
    StockCheckRequest,
    StockCheckResult,
    StockMovement,
    WarehouseValue,
)
from warehouse_manager.stock_service import StockService

ERROR_STATUS: dict[type[WarehouseError], int] = {
    ProductNotFoundError: status.HTTP_404_NOT_FOUND,
    DuplicateProductError: status.HTTP_409_CONFLICT,
    InsufficientStockError: status.HTTP_409_CONFLICT,
    InvalidQuantityError: 422,
    DomainValidationError: 422,
}
ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
}


logger = logging.getLogger("warehouse_manager.api")


def create_app(
    session_factory: sessionmaker[Session] | None = None,
    settings: Settings | None = None,
    self_url: str | None = None,
    http_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    if session_factory is None:
        session_factory = make_session_factory(create_db_engine(settings.database_url))

    factory = session_factory
    app_settings = settings

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(app_settings.log_level)
        bind = factory.kw.get("bind")
        if bind is not None:
            create_tables(bind)  # idempotent; production schema is managed by Alembic
        logger.info(
            "%s %s started (%s)", app_settings.app_name, __version__, app_settings.environment
        )
        yield
        logger.info("%s stopped", app_settings.app_name)

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=__version__,
        description="Stock management: products, receipts, write-offs, history (variant 10).",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = factory
    app.state.self_url = self_url or settings.stock_api_url
    app.state.http_transport = http_transport

    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        logger.info(
            "%s %s -> %s (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - start) * 1000,
        )
        return response

    @app.exception_handler(WarehouseError)
    async def warehouse_error_handler(request: Request, error: WarehouseError) -> JSONResponse:
        code = next(
            (value for kind, value in ERROR_STATUS.items() if isinstance(error, kind)),
            status.HTTP_400_BAD_REQUEST,
        )
        return JSONResponse(
            status_code=code, content={"error": type(error).__name__, "detail": str(error)}
        )

    _register_routes(app)
    return app


def get_session(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_service(session: Annotated[Session, Depends(get_session)]) -> StockService:
    return StockService(session)


def require_api_key(request: Request, x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Write endpoints are protected when API_KEY is configured (a secret from the environment)."""
    expected = request.app.state.settings.api_key
    if expected is None:
        return
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected.get_secret_value()):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


ServiceDep = Annotated[StockService, Depends(get_service)]
WriteAccess = [Depends(require_api_key)]
SortField = Literal["code", "name", "quantity", "price", "category"]


def _register_routes(app: FastAPI) -> None:
    @app.get("/", tags=["info"])
    async def root() -> dict[str, str]:
        return {"service": "warehouse-manager", "version": __version__, "docs": "/docs"}

    @app.get("/health", tags=["info"])
    async def health(request: Request, response: Response) -> dict[str, str]:
        """Liveness/readiness probe for Docker HEALTHCHECK and monitoring."""
        database = "ok"
        try:
            with request.app.state.session_factory() as session:
                session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            database = "unavailable"
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "ok" if database == "ok" else "degraded",
            "environment": request.app.state.settings.environment,
            "version": __version__,
            "database": database,
        }

    @app.get("/products", response_model=list[ProductRead], tags=["products"])
    async def list_products(
        service: ServiceDep,
        category: str | None = None,
        search: Annotated[str | None, Query(max_length=100)] = None,
        sort_by: SortField = "code",
        descending: bool = False,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[ProductModel]:
        return service.products.list_all(
            category=category,
            name_contains=search,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    @app.get("/products/low-stock", response_model=list[ProductRead], tags=["products"])
    async def low_stock(service: ServiceDep) -> list[ProductModel]:
        return service.low_stock()

    @app.get(
        "/products/{product_id}", response_model=ProductRead, responses=ERRORS, tags=["products"]
    )
    async def get_product(product_id: int, service: ServiceDep) -> ProductModel:
        return service.get_product(product_id)

    @app.post(
        "/products",
        response_model=ProductRead,
        status_code=status.HTTP_201_CREATED,
        responses=ERRORS,
        tags=["products"],
        dependencies=WriteAccess,
    )
    async def create_product(payload: ProductCreate, service: ServiceDep) -> ProductModel:
        return service.create_product(**payload.model_dump())

    @app.patch(
        "/products/{product_id}",
        response_model=ProductRead,
        responses=ERRORS,
        tags=["products"],
        dependencies=WriteAccess,
    )
    async def update_product(
        product_id: int, payload: ProductUpdate, service: ServiceDep
    ) -> ProductModel:
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=422, detail="No fields to update")
        return service.update_product(product_id, **changes)

    @app.delete(
        "/products/{product_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        responses=ERRORS,
        tags=["products"],
        dependencies=WriteAccess,
    )
    async def delete_product(product_id: int, service: ServiceDep) -> Response:
        service.delete_product(product_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/products/{product_id}/incoming",
        response_model=OperationRead,
        status_code=status.HTTP_201_CREATED,
        responses=ERRORS,
        tags=["stock"],
        dependencies=WriteAccess,
    )
    async def incoming(product_id: int, movement: StockMovement, service: ServiceDep) -> object:
        product = service.get_product(product_id)
        return service.receive(product.code, movement.quantity, movement.note)

    @app.post(
        "/products/{product_id}/write-off",
        response_model=OperationRead,
        status_code=status.HTTP_201_CREATED,
        responses=ERRORS,
        tags=["stock"],
        dependencies=WriteAccess,
    )
    async def write_off(product_id: int, movement: StockMovement, service: ServiceDep) -> object:
        product = service.get_product(product_id)
        return service.write_off(product.code, movement.quantity, movement.note)

    @app.get("/stock/operations", response_model=list[OperationRead], tags=["stock"])
    async def operations(
        service: ServiceDep,
        product_code: str | None = None,
        operation_type: Literal["incoming", "write-off"] | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> object:
        return service.operations.history(product_code, operation_type, limit)

    @app.get("/stock/value", response_model=WarehouseValue, tags=["stock"])
    async def warehouse_value(service: ServiceDep) -> WarehouseValue:
        return WarehouseValue(
            total_value=service.warehouse_value(),
            positions=service.products.count(),
            low_stock_positions=len(service.low_stock()),
        )

    @app.post("/stock/check", response_model=StockCheckReport, tags=["stock"])
    async def check_stock(payload: StockCheckRequest, request: Request) -> StockCheckReport:
        """Check several products concurrently through the HTTP API (HTTPX + asyncio)."""
        try:
            raw = await check_stock_levels(
                base_url=request.app.state.self_url,
                product_ids=payload.product_ids,
                concurrency=5,
                timeout=10.0,
                retry=RetryPolicy(attempts=3, base_delay=0.05),
                transport=request.app.state.http_transport,
            )
        except TimeoutError:
            raise HTTPException(status_code=504, detail="Stock check timed out") from None
        results = [StockCheckResult(**item) for item in raw]
        return StockCheckReport(
            checked=len(results),
            failed=sum(1 for result in results if result.error),
            low_stock=[result.code for result in results if result.is_low_stock and result.code],
            results=results,
        )


app = create_app()
