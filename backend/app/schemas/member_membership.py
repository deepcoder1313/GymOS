from uuid import UUID
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, ConfigDict


class MemberMembershipCreate(BaseModel):
    member_id: UUID
    plan_id: UUID
    start_date: datetime
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class MemberMembershipUpdate(BaseModel):
    start_date: datetime | None = None
    end_date: datetime | None = None
    price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    status: str | None = None


class MemberMembershipResponse(BaseModel):
    id: UUID
    gym_id: UUID
    member_id: UUID
    plan_id: UUID
    start_date: datetime
    end_date: datetime
    price: Decimal
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class MemberMembershipTrainerResponse(BaseModel):
    id: UUID
    gym_id: UUID
    member_id: UUID
    plan_id: UUID
    start_date: datetime
    end_date: datetime
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

