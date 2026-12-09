from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StaffCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    role: str = Field(min_length=2, max_length=30)


class StaffUpdate(BaseModel):
    role: str | None = Field(default=None, min_length=2, max_length=30)
    is_active: bool | None = None


class StaffResponse(BaseModel):
    id: UUID
    gym_id: UUID
    user_id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
