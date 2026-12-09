"""Customers and their addresses."""
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import IsActiveMixin, TimestampMixin, UUIDPrimaryKeyMixin


CUSTOMER_TYPES = ("INDIVIDUAL", "BUSINESS")
ADDRESS_TYPES = ("HOME", "OFFICE", "BILLING", "SHIPPING", "OTHER")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Customer(UUIDPrimaryKeyMixin, IsActiveMixin, TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (CheckConstraint(_in("customer_type", CUSTOMER_TYPES), name="customer_type"),)

    customer_code: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    customer_type: Mapped[str] = mapped_column(String(20), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(200))
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(255), index=True)
    phone: Mapped[str | None] = mapped_column(String(30))

    addresses: Mapped[list["CustomerAddress"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", passive_deletes=True
    )


class CustomerAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customer_addresses"
    __table_args__ = (CheckConstraint(_in("address_type", ADDRESS_TYPES), name="address_type"),)

    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    address_type: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state_province: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    is_default: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))

    customer: Mapped[Customer] = relationship(back_populates="addresses")
