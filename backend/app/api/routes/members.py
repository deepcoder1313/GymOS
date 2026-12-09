
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import Member, AuditLog
from app.schemas.member import (
    MemberCreate,
    MemberUpdate,
    MemberResponse,
)
from app.core.dependencies import get_current_gym_id
from app.core.permissions import Permission, has_permission, require_permissions


router = APIRouter(
    prefix="/members",
    tags=["Members"],
)


def create_audit_log(
    db: Session,
    gym_id: UUID,
    user_id: UUID,
    action: str,
    entity_id: UUID,
    description: str,
):
    audit_log = AuditLog(
        gym_id=gym_id,
        user_id=user_id,
        action=action,
        entity_type="member",
        entity_id=str(entity_id),
        description=description,
    )

    db.add(audit_log)


# Create a member
@router.post(
    "/",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_member(
    member_data: MemberCreate,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERS_WRITE)
    ),
    db: Session = Depends(get_db),
):
    member = Member(
        gym_id=gym_id,
        **member_data.model_dump(),
    )

    db.add(member)
    db.flush()

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="MEMBER_CREATED",
        entity_id=member.id,
        description=f"Created member: {member.full_name}",
    )

    db.commit()
    db.refresh(member)

    return member


# List members belonging to the authenticated gym
@router.get("/", response_model=list[MemberResponse])
def get_members(
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERS_READ)
    ),
    db: Session = Depends(get_db),
):
    return (
        db.query(Member)
        .filter(Member.gym_id == gym_id)
        .order_by(Member.joined_at.desc())
        .all()
    )


# Get one member
@router.get("/{member_id}", response_model=MemberResponse)
def get_member(
    member_id: UUID,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERS_READ)
    ),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(
        Member.id == member_id,
        Member.gym_id == gym_id,
    ).first()

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Member not found",
        )

    return member


# Update a member
@router.patch("/{member_id}", response_model=MemberResponse)
def update_member(
    member_id: UUID,
    member_data: MemberUpdate,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERS_WRITE)
    ),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(
        Member.id == member_id,
        Member.gym_id == gym_id,
    ).first()

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Member not found",
        )

    update_data = member_data.model_dump(exclude_unset=True)

    if "is_active" in update_data and update_data["is_active"] is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="is_active cannot be null",
        )

    status_changed = (
        "is_active" in update_data
        and update_data["is_active"] != member.is_active
    )
    if status_changed and not has_permission(
        current_user.get("role", ""),
        Permission.MEMBERS_DEACTIVATE,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to change member status",
        )

    profile_fields = set(update_data) - {"is_active"}

    for key, value in update_data.items():
        setattr(member, key, value)

    if status_changed:
        if profile_fields:
            create_audit_log(
                db=db,
                gym_id=gym_id,
                user_id=current_user["user"].id,
                action="MEMBER_UPDATED",
                entity_id=member.id,
                description=f"Updated member: {member.full_name}",
            )
        status_action = "MEMBER_REACTIVATED" if member.is_active else "MEMBER_DEACTIVATED"
        status_description = "Reactivated" if member.is_active else "Deactivated"
        create_audit_log(
            db=db,
            gym_id=gym_id,
            user_id=current_user["user"].id,
            action=status_action,
            entity_id=member.id,
            description=f"{status_description} member: {member.full_name}",
        )
    else:
        create_audit_log(
            db=db,
            gym_id=gym_id,
            user_id=current_user["user"].id,
            action="MEMBER_UPDATED",
            entity_id=member.id,
            description=f"Updated member: {member.full_name}",
        )

    db.commit()
    db.refresh(member)

    return member


# Soft-delete a member
@router.delete("/{member_id}")
def delete_member(
    member_id: UUID,
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.MEMBERS_DEACTIVATE)
    ),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(
        Member.id == member_id,
        Member.gym_id == gym_id,
    ).first()

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Member not found",
        )

    if not member.is_active:
        raise HTTPException(
            status_code=409,
            detail="Member is already deactivated",
        )

    member.is_active = False

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="MEMBER_DEACTIVATED",
        entity_id=member.id,
        description=f"Deactivated member: {member.full_name}",
    )

    db.commit()

    return {
        "message": "Member deactivated successfully"
    }
