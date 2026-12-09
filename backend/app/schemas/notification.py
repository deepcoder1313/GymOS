from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NotificationCreate(BaseModel):
    user_id: UUID | None = None
    title: str = Field(min_length=1, max_length=150)
    message: str = Field(min_length=1)
    notification_type: str = Field(min_length=1, max_length=50)


class NotificationResponse(BaseModel):
    id: UUID
    gym_id: UUID
    user_id: UUID | None
    title: str
    message: str
    notification_type: str
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)