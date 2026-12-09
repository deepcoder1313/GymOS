
from uuid import UUID
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, ConfigDict


class MembershipPlanCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    duration_days: int = Field(gt=0, le=3650)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    description: str | None = None


class MembershipPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    duration_days: int | None = Field(default=None, gt=0, le=3650)
    price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    description: str | None = None
    is_active: bool | None = None


class MembershipPlanResponse(BaseModel):
    id: UUID
    gym_id: UUID
    name: str
    duration_days: int
    price: Decimal
    description: str | None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
