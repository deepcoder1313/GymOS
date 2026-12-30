from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_super_admin
from app.db.database import get_platform_db
from app.models import Gym

router = APIRouter(
    prefix="/admin",
    tags=["Super Admin"],
)


class GymSummaryResponse(BaseModel):
    id: UUID
    name: str
    email: str
    phone: str | None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GymStatusUpdate(BaseModel):
    is_active: bool


@router.get("/gyms", response_model=list[GymSummaryResponse])
def list_all_gyms(
    db: Session = Depends(get_platform_db),
    current_user: dict = Depends(require_super_admin),
):
    return db.scalars(select(Gym).order_by(Gym.created_at.desc())).all()


@router.get("/gyms/{gym_id}", response_model=GymSummaryResponse)
def get_gym_detail(
    gym_id: UUID,
    db: Session = Depends(get_platform_db),
    current_user: dict = Depends(require_super_admin),
):
    gym = db.get(Gym, gym_id)
    if not gym:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gym not found",
        )
    return gym


@router.patch("/gyms/{gym_id}/status", response_model=GymSummaryResponse)
def update_gym_status(
    gym_id: UUID,
    data: GymStatusUpdate,
    db: Session = Depends(get_platform_db),
    current_user: dict = Depends(require_super_admin),
):
    gym = db.get(Gym, gym_id)
    if not gym:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gym not found",
        )
    gym.is_active = data.is_active
    db.commit()
    db.refresh(gym)
    return gym
