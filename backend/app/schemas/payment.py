
from uuid import UUID
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, ConfigDict


class PaymentCreate(BaseModel):
    member_id: UUID
    membership_id: UUID | None = None
    amount: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
    )
    payment_method: str = Field(
        min_length=1,
        max_length=30,
    )
    transaction_reference: str | None = Field(
        default=None,
        max_length=150,
    )
    notes: str | None = None


class PaymentUpdate(BaseModel):
    amount: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
    )
    payment_method: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
    )
    transaction_reference: str | None = Field(
        default=None,
        max_length=150,
    )
    status: str | None = None
    notes: str | None = None


class PaymentResponse(BaseModel):
    id: UUID
    gym_id: UUID
    member_id: UUID
    membership_id: UUID | None
    amount: Decimal
    payment_method: str
    transaction_reference: str | None
    status: str
    notes: str | None
    paid_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
