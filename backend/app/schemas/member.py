
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, ConfigDict


class MemberCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str = Field(min_length=7, max_length=20)
    gender: str | None = Field(default=None, max_length=20)
    date_of_birth: datetime | None = None
    address: str | None = None
    emergency_contact: str | None = Field(default=None, max_length=20)
    trainer_user_id: UUID | None = None


class MemberUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=20)
    gender: str | None = Field(default=None, max_length=20)
    date_of_birth: datetime | None = None
    address: str | None = None
    emergency_contact: str | None = Field(default=None, max_length=20)
    trainer_user_id: UUID | None = None
    is_active: bool | None = None


class MemberResponse(BaseModel):
    id: UUID
    gym_id: UUID
    trainer_user_id: UUID | None = None
    full_name: str
    email: str | None
    phone: str
    gender: str | None
    date_of_birth: datetime | None
    address: str | None
    emergency_contact: str | None
    is_active: bool
    joined_at: datetime

    model_config = ConfigDict(from_attributes=True)
