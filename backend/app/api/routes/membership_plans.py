
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import MembershipPlan
from app.schemas.membership_plan import (
    MembershipPlanCreate,
    MembershipPlanUpdate,
    MembershipPlanResponse,
)
from app.core.dependencies import get_current_gym_id
from app.core.permissions import Permission, require_permissions


router = APIRouter(
    prefix="/membership-plans",
    tags=["Membership Plans"],
)


# Create a membership plan
@router.post(
    "/",
    response_model=MembershipPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_membership_plan(
    plan_data: MembershipPlanCreate,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.PLANS_MANAGE)
    ),
    db: Session = Depends(get_db),
):
    plan = MembershipPlan(
        gym_id=gym_id,
        **plan_data.model_dump(),
    )

    db.add(plan)
    db.commit()
    db.refresh(plan)

    return plan


# List membership plans for the authenticated gym
@router.get("/", response_model=list[MembershipPlanResponse])
def get_membership_plans(
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.PLANS_READ)
    ),
    db: Session = Depends(get_db),
):
    return (
        db.query(MembershipPlan)
        .filter(MembershipPlan.gym_id == gym_id)
        .order_by(MembershipPlan.created_at.desc())
        .all()
    )


# Get one membership plan
@router.get("/{plan_id}", response_model=MembershipPlanResponse)
def get_membership_plan(
    plan_id: UUID,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.PLANS_READ)
    ),
    db: Session = Depends(get_db),
):
    plan = db.query(MembershipPlan).filter(
        MembershipPlan.id == plan_id,
        MembershipPlan.gym_id == gym_id,
    ).first()

    if not plan:
        raise HTTPException(
            status_code=404,
            detail="Membership plan not found",
        )

    return plan


# Update a membership plan
@router.patch("/{plan_id}", response_model=MembershipPlanResponse)
def update_membership_plan(
    plan_id: UUID,
    plan_data: MembershipPlanUpdate,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.PLANS_MANAGE)
    ),
    db: Session = Depends(get_db),
):
    plan = db.query(MembershipPlan).filter(
        MembershipPlan.id == plan_id,
        MembershipPlan.gym_id == gym_id,
    ).first()

    if not plan:
        raise HTTPException(
            status_code=404,
            detail="Membership plan not found",
        )

    update_data = plan_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(plan, key, value)

    db.commit()
    db.refresh(plan)

    return plan


# Deactivate a membership plan
@router.delete("/{plan_id}")
def deactivate_membership_plan(
    plan_id: UUID,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.PLANS_MANAGE)
    ),
    db: Session = Depends(get_db),
):
    plan = db.query(MembershipPlan).filter(
        MembershipPlan.id == plan_id,
        MembershipPlan.gym_id == gym_id,
    ).first()

    if not plan:
        raise HTTPException(
            status_code=404,
            detail="Membership plan not found",
        )

    plan.is_active = False

    db.commit()

    return {
        "message": "Membership plan deactivated successfully"
    }
