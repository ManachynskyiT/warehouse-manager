"""Pydantic schemas of the REST API (request validation and response models)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

CODE_PATTERN = r"^[A-Za-z]{1,5}-\d{3,7}$"


class ProductCreate(BaseModel):
    code: str = Field(pattern=CODE_PATTERN, examples=["P-010"])
    name: str = Field(min_length=1, max_length=200, examples=["Desk 140x70"])
    price: float = Field(ge=0, examples=[7200.0])
    quantity: int = Field(default=0, ge=0)
    category: str = Field(default="general", min_length=1, max_length=50)
    minimum_stock: int = Field(default=5, ge=0)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


class ProductUpdate(BaseModel):
    """PATCH: every field is optional; quantity is changed only by stock operations."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    price: float | None = Field(default=None, ge=0)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    minimum_stock: int | None = Field(default=None, ge=0)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    quantity: int
    price: float
    category: str
    minimum_stock: int
    total_value: float
    is_low_stock: bool


class StockMovement(BaseModel):
    quantity: int = Field(gt=0, le=1_000_000, examples=[10])
    note: str | None = Field(default=None, max_length=200)


class OperationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    operation_type: str
    quantity: int
    quantity_after: int
    note: str | None
    created_at: datetime


class WarehouseValue(BaseModel):
    total_value: float
    currency: str = "UAH"
    positions: int
    low_stock_positions: int


class StockCheckRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=100, examples=[[1, 2, 3]])


class StockCheckResult(BaseModel):
    product_id: int
    code: str | None = None
    quantity: int | None = None
    is_low_stock: bool | None = None
    error: str | None = None


class StockCheckReport(BaseModel):
    checked: int
    failed: int
    low_stock: list[str]
    results: list[StockCheckResult]


class ErrorResponse(BaseModel):
    error: str
    detail: str
