	

from uuid import UUID
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import (
    Member,
    MembershipPlan,
    MemberMembership,
    AuditLog,
)
from app.schemas.member_membership import (
    MemberMembershipCreate,
    MemberMembershipUpdate,
    MemberMembershipResponse,
    MemberMembershipTrainerResponse,
)
from app.core.dependencies import get_current_gym_id
from app.core.permissions import Permission, require_permissions


router = APIRouter(
    prefix="/member-memberships",
    tags=["Member Memberships"],
)


def create_audit_log(
    db: Session,
    gym_id: UUID,
    user_id: UUID,
    action: str,
    membership_id: UUID,
    description: str,
):
    db.add(
        AuditLog(
            gym_id=gym_id,
            user_id=user_id,
            action=action,
            entity_type="membership",
            entity_id=str(membership_id),
            description=description,
        )
    )


# CREATE MEMBERSHIP
@router.post(
    "/",
    response_model=MemberMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_membership(
    data: MemberMembershipCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERSHIPS_CREATE)
    ),
):
    member = db.query(Member).filter(
        Member.id == data.member_id,
        Member.gym_id == gym_id,
        Member.is_active.is_(True),
    ).first()

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Active member not found in this gym",
        )

    plan = db.query(MembershipPlan).filter(
        MembershipPlan.id == data.plan_id,
        MembershipPlan.gym_id == gym_id,
        MembershipPlan.is_active.is_(True),
    ).first()

    if not plan:
        raise HTTPException(
            status_code=404,
            detail="Active membership plan not found",
        )

    end_date = data.start_date + timedelta(
        days=plan.duration_days
    )

    membership = MemberMembership(
        gym_id=gym_id,
        member_id=data.member_id,
        plan_id=data.plan_id,
        start_date=data.start_date,
        end_date=end_date,
        price=data.price,
        status="active",
    )

    db.add(membership)
    db.flush()

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="MEMBERSHIP_CREATED",
        membership_id=membership.id,
        description=f"Created membership for {member.full_name}",
    )

    db.commit()
    db.refresh(membership)

    return membership


# LIST MEMBERSHIPS
@router.get(
    "/",
    response_model=list[MemberMembershipResponse | MemberMembershipTrainerResponse],
)
def list_memberships(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERSHIPS_READ)
    ),
):
    query = db.query(MemberMembership).join(
        Member,
        (Member.id == MemberMembership.member_id)
        & (Member.gym_id == MemberMembership.gym_id),
    ).filter(
        MemberMembership.gym_id == gym_id
    )

    if current_user.get("role") == "trainer":
        query = query.filter(
            Member.trainer_user_id == current_user["user"].id
        )
        return [
            MemberMembershipTrainerResponse.model_validate(item)
            for item in query.order_by(
                MemberMembership.created_at.desc()
            ).all()
        ]

    return query.order_by(MemberMembership.created_at.desc()).all()


# GET MEMBERSHIP BY ID
@router.get(
    "/{membership_id}",
    response_model=MemberMembershipResponse | MemberMembershipTrainerResponse,
)
def get_membership(
    membership_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERSHIPS_READ)
    ),
):
    query = db.query(MemberMembership).join(
        Member,
        (Member.id == MemberMembership.member_id)
        & (Member.gym_id == MemberMembership.gym_id),
    ).filter(
        MemberMembership.id == membership_id,
        MemberMembership.gym_id == gym_id,
    )

    if current_user.get("role") == "trainer":
        query = query.filter(
            Member.trainer_user_id == current_user["user"].id
        )

    membership = query.first()

    if not membership:
        raise HTTPException(
            status_code=404,
            detail="Membership not found",
        )

    if current_user.get("role") == "trainer":
        return MemberMembershipTrainerResponse.model_validate(membership)

    return membership


# UPDATE MEMBERSHIP
@router.patch(
    "/{membership_id}",
    response_model=MemberMembershipResponse,
)
def update_membership(
    membership_id: UUID,
    data: MemberMembershipUpdate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERSHIPS_MANAGE)
    ),
):
    membership = db.query(MemberMembership).filter(
        MemberMembership.id == membership_id,
        MemberMembership.gym_id == gym_id,
    ).first()

    if not membership:
        raise HTTPException(
            status_code=404,
            detail="Membership not found",
        )

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No update data provided",
        )

    for field, value in update_data.items():
        if value is None:
            raise HTTPException(
                status_code=400,
                detail=f"{field} cannot be null",
            )
        setattr(membership, field, value)

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="MEMBERSHIP_UPDATED",
        membership_id=membership.id,
        description=f"Updated membership {membership.id}",
    )

    db.commit()
    db.refresh(membership)

    return membership


# CANCEL MEMBERSHIP
@router.delete("/{membership_id}")
def cancel_membership(
    membership_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERSHIPS_MANAGE)
    ),
):
    membership = db.query(MemberMembership).filter(
        MemberMembership.id == membership_id,
        MemberMembership.gym_id == gym_id,
    ).first()

    if not membership:
        raise HTTPException(
            status_code=404,
            detail="Membership not found",
        )

    if membership.status == "cancelled":
        raise HTTPException(
            status_code=409,
            detail="Membership is already cancelled",
        )

    membership.status = "cancelled"

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="MEMBERSHIP_CANCELLED",
        membership_id=membership.id,
        description=f"Cancelled membership {membership.id}",
    )

    db.commit()

    return {
        "message": "Membership cancelled successfully"
    }
