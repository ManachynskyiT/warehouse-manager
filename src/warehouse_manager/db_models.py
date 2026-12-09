"""SQLAlchemy ORM models: tables `products` and `stock_operations` (one-to-many)."""

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from warehouse_manager.database import Base
from warehouse_manager.models import Product, WarehouseItem
from warehouse_manager.value_objects import Money, ProductCode

OPERATION_TYPES = ("incoming", "write-off")


def _now() -> datetime:
    return datetime.now(UTC)


class ProductModel(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_products_quantity_non_negative"),
        CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
        CheckConstraint("minimum_stock >= 0", name="ck_products_minimum_stock_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False))
    category: Mapped[str] = mapped_column(String(50), default="general")
    # Added by migration 0002_add_minimum_stock
    minimum_stock: Mapped[int] = mapped_column(Integer, default=5, server_default="5")

    operations: Mapped[list["StockOperationModel"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="StockOperationModel.id",
    )

    @property
    def total_value(self) -> float:
        return round(self.quantity * self.price, 2)

    @property
    def is_low_stock(self) -> bool:
        return self.quantity < self.minimum_stock

    def to_domain(self) -> WarehouseItem:
        product = Product(ProductCode(self.code), self.name, Money(self.price), self.category)
        return WarehouseItem(product, self.quantity, self.minimum_stock)

    def __repr__(self) -> str:
        return f"ProductModel(code={self.code!r}, quantity={self.quantity}, price={self.price})"


class StockOperationModel(Base):
    __tablename__ = "stock_operations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_stock_operations_quantity_positive"),
        CheckConstraint(
            "operation_type IN ('incoming', 'write-off')", name="ck_stock_operations_type"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True
    )
    operation_type: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int] = mapped_column(Integer)
    quantity_after: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    product: Mapped[ProductModel] = relationship(back_populates="operations")

    def __repr__(self) -> str:
        return (
            f"StockOperationModel(product_id={self.product_id}, "
            f"type={self.operation_type!r}, quantity={self.quantity})"
        )
