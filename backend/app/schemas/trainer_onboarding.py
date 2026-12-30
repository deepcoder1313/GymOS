from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TrainerInvitationCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=16, pattern=r"^\+?[0-9]{10,15}$")


class TrainerInvitationCreated(BaseModel):
    id: UUID
    activation_url: str
    expires_in_minutes: int = 15


class TrainerInvitationSummary(BaseModel):
    id: UUID
    gym_id: UUID
    full_name: str
    email: str
    phone: str
    status: Literal["pending", "consumed", "revoked", "expired"]
    expires_at: datetime
    consumed_at: datetime | None = None
    revoked_at: datetime | None = None
    otp_sent_at: datetime | None = None
    otp_send_count: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TrainerOTPRequested(BaseModel):
    message: str
    provider: str
    expires_in_minutes: int = 5


class TrainerOTPVerify(BaseModel):
    otp: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class TrainerActivationResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str = "trainer"
