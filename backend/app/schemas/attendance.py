
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AttendanceResponse(BaseModel):
    id: UUID
    gym_id: UUID
    member_id: UUID
    check_in: datetime
    check_out: datetime | None
    status: str

    model_config = ConfigDict(from_attributes=True)
