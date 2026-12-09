
from uuid import UUID
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, ConfigDict


class ExpenseCreate(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=100)
    amount: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
    )
    description: str | None = None
    expense_date: datetime

    model_config = ConfigDict(extra="forbid")


class ExpenseUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )
    category: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )
    amount: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
    )
    description: str | None = None
    expense_date: datetime | None = None

    model_config = ConfigDict(extra="forbid")


class ExpenseResponse(BaseModel):
    id: UUID
    gym_id: UUID
    title: str
    category: str
    amount: Decimal
    description: str | None
    expense_date: datetime
    status: str
    created_by: UUID | None
    approved_by: UUID | None
    approved_at: datetime | None
    is_deleted: bool
    deleted_by: UUID | None
    deleted_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
