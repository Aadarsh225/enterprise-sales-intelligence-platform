"""Request bodies for payments recorded against orders."""
import uuid
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

PaymentMethod = Literal["CASH", "CARD", "BANK_TRANSFER", "ONLINE", "OTHER"]
PaymentStatus = Literal["PENDING", "COMPLETED", "FAILED", "REFUNDED", "CANCELLED"]


class PaymentUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    payment_method: PaymentMethod
    payment_status: PaymentStatus = "COMPLETED"
    # NUMERIC(12,2): at most 10 digits before and 2 after the decimal point.
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    # External reference such as a card or bank transaction id. Generated when omitted.
    payment_reference: str | None = Field(default=None, min_length=3, max_length=100)
    # When the money moved; defaults to now. Must include a time zone.
    transaction_date: AwareDatetime | None = None


class PaymentCreate(PaymentUpdate):
    order_id: uuid.UUID
