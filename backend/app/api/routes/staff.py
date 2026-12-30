import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.core.audit import build_field_diff, record_audit_log
from app.core.dependencies import get_current_gym_id
from app.core.permissions import GymRole, Permission, require_permissions
from app.core.security import hash_password
from app.db.database import get_db, set_creating_user_context
from app.models import GymUser, User
from app.models.member import Member
from app.schemas.staff import StaffCreate, StaffResponse, StaffUpdate

router = APIRouter(
    prefix="/staff",
    tags=["Staff Management"],
)

ASSIGNABLE_STAFF_ROLES = {GymRole.MANAGER.value, GymRole.RECEPTIONIST.value}
PRIVILEGED_OR_DISALLOWED_ROLES = {"super_admin", GymRole.OWNER.value, "gym_owner"}


def _validate_staff_role(role: str) -> str:
    normalized = role.strip().lower()
    if normalized in PRIVILEGED_OR_DISALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot assign privileged role through gym staff management",
        )
    if normalized not in ASSIGNABLE_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Role must be 'manager' or 'receptionist'",
        )
    return normalized


def _to_staff_response(gym_user: GymUser, user: User) -> StaffResponse:
    return StaffResponse(
        id=gym_user.id,
        gym_id=gym_user.gym_id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=gym_user.role,
        is_active=gym_user.is_active,
        created_at=gym_user.created_at,
        updated_at=gym_user.updated_at,
    )


@router.post(
    "/",
    response_model=StaffResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_staff_member(
    data: StaffCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_CREATE)),
):
    role = _validate_staff_role(data.role)
    email = data.email.strip().lower()
    new_user_id = uuid.uuid4()

    try:
        # Allow RETURNING on users INSERT under tenant RLS for this new user only.
        set_creating_user_context(db, new_user_id)

        user = User(
            id=new_user_id,
            full_name=data.full_name.strip(),
            email=email,
            hashed_password=hash_password(data.password),
            is_active=True,
            is_super_admin=False,
        )
        db.add(user)
        db.flush()

        gym_user = GymUser(
            gym_id=gym_id,
            user_id=user.id,
            role=role,
            is_active=True,
        )
        db.add(gym_user)
        db.flush()

        record_audit_log(
            db=db,
            gym_id=gym_id,
            user_id=current_user["user"].id,
            action="STAFF_CREATED",
            entity_type="gym_user",
            entity_id=gym_user.id,
            description=f"Created {role} staff account for {email}",
            changes={
                "role": role,
                "email": email,
                "full_name": user.full_name,
                "is_active": True,
            },
        )

        db.commit()
        db.refresh(gym_user)
        db.refresh(
            user,
            attribute_names=[
                "id", "full_name", "email", "is_active", "is_super_admin", "created_at"
            ],
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    return _to_staff_response(gym_user, user)


@router.get("/", response_model=list[StaffResponse])
def list_staff_members(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_READ)),
):
    rows = db.execute(
        select(GymUser, User)
        .options(
            load_only(
                User.id, User.full_name, User.email, User.is_active,
                User.is_super_admin, User.created_at,
            )
        )
        .join(User, User.id == GymUser.user_id)
        .where(GymUser.gym_id == gym_id)
        .order_by(GymUser.created_at.desc())
    ).all()

    return [_to_staff_response(gym_user, user) for gym_user, user in rows]


@router.get("/{staff_id}", response_model=StaffResponse)
def get_staff_member(
    staff_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_READ)),
):
    row = db.execute(
        select(GymUser, User)
        .options(
            load_only(
                User.id, User.full_name, User.email, User.is_active,
                User.is_super_admin, User.created_at,
            )
        )
        .join(User, User.id == GymUser.user_id)
        .where(
            GymUser.id == staff_id,
            GymUser.gym_id == gym_id,
        )
        .with_for_update(of=GymUser)
    ).first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff member not found",
        )

    gym_user, user = row
    return _to_staff_response(gym_user, user)


@router.patch("/{staff_id}", response_model=StaffResponse)
def update_staff_member(
    staff_id: UUID,
    data: StaffUpdate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_UPDATE)),
):
    row = db.execute(
        select(GymUser, User)
        .options(
            load_only(
                User.id, User.full_name, User.email, User.is_active,
                User.is_super_admin, User.created_at,
            )
        )
        .join(User, User.id == GymUser.user_id)
        .where(
            GymUser.id == staff_id,
            GymUser.gym_id == gym_id,
        )
        .with_for_update(of=GymUser)
    ).first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff member not found",
        )

    gym_user, user = row

    if gym_user.user_id == current_user["user"].id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot modify your own owner membership via staff endpoint",
        )

    if gym_user.role == GymRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify a gym owner account via staff endpoint",
        )

    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update data provided",
        )

    old_values = {
        "role": gym_user.role,
        "is_active": gym_user.is_active,
    }

    if "role" in update_data:
        if update_data["role"] is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="role cannot be null",
            )
        requested_role = update_data["role"].strip().lower()
        if requested_role == GymRole.TRAINER.value:
            if gym_user.role != GymRole.TRAINER.value:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Trainer accounts must be created through verified QR/OTP onboarding",
                )
            update_data["role"] = requested_role
        else:
            if gym_user.role == GymRole.TRAINER.value:
                assigned_member = db.execute(
                    select(Member.id)
                    .where(
                        Member.gym_id == gym_id,
                        Member.trainer_user_id == gym_user.user_id,
                    )
                    .limit(1)
                ).first()
                if assigned_member:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "Cannot change this Trainer's role while members are assigned. "
                            "Reassign or unassign all members first."
                        ),
                    )
            update_data["role"] = _validate_staff_role(requested_role)

    if "is_active" in update_data and update_data["is_active"] is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="is_active cannot be null",
        )

    if (
        gym_user.role == GymRole.TRAINER.value
        and update_data.get("is_active") is False
    ):
        assigned_member = db.execute(
            select(Member.id)
            .where(
                Member.gym_id == gym_id,
                Member.trainer_user_id == gym_user.user_id,
            )
            .limit(1)
        ).first()

        if assigned_member:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Cannot deactivate this Trainer while members are assigned. "
                    "Reassign or unassign all members first."
                ),
            )

    for key, value in update_data.items():
        setattr(gym_user, key, value)

    diff = build_field_diff(old_values, update_data)
    if diff:
        record_audit_log(
            db=db,
            gym_id=gym_id,
            user_id=current_user["user"].id,
            action="STAFF_UPDATED",
            entity_type="gym_user",
            entity_id=gym_user.id,
            description=f"Updated staff member {user.email}",
            changes=diff,
        )

    db.commit()
    db.refresh(gym_user)
    return _to_staff_response(gym_user, user)
