
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import Attendance, Member
from app.core.dependencies import get_current_gym_id
from app.core.permissions import Permission, require_permissions, require_any_permissions
from app.schemas.attendance import AttendanceResponse

router = APIRouter(
    prefix="/attendance",
    tags=["Attendance"],
)


# MEMBER CHECK-IN
@router.post(
    "/check-in/{member_id}",
    response_model=AttendanceResponse,
    status_code=status.HTTP_201_CREATED,
)
def check_in(
    member_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.ATTENDANCE_MANAGE)
    ),
):
    member = db.query(Member).filter(
        Member.id == member_id,
        Member.gym_id == gym_id,
        Member.is_active == True,
    ).first()

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Active member not found in this gym",
        )

    active_attendance = db.query(Attendance).filter(
        Attendance.member_id == member_id,
        Attendance.gym_id == gym_id,
        Attendance.check_out.is_(None),
    ).first()

    if active_attendance:
        raise HTTPException(
            status_code=409,
            detail="Member is already checked in",
        )

    attendance = Attendance(
        gym_id=gym_id,
        member_id=member_id,
        check_in=datetime.now(timezone.utc),
        status="present",
    )

    db.add(attendance)
    db.commit()
    db.refresh(attendance)

    return attendance


# MEMBER CHECK-OUT
@router.post(
    "/check-out/{member_id}",
    response_model=AttendanceResponse,
)
def check_out(
    member_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.ATTENDANCE_MANAGE)
    ),
):
    attendance = db.query(Attendance).filter(
        Attendance.member_id == member_id,
        Attendance.gym_id == gym_id,
        Attendance.check_out.is_(None),
    ).order_by(Attendance.check_in.desc()).first()

    if not attendance:
        raise HTTPException(
            status_code=404,
            detail="No active check-in found for this member",
        )

    attendance.check_out = datetime.now(timezone.utc)

    db.commit()
    db.refresh(attendance)

    return attendance


# LIST ATTENDANCE RECORDS
@router.get(
    "/",
    response_model=list[AttendanceResponse],
)
def list_attendance(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_any_permissions(Permission.ATTENDANCE_READ, Permission.ATTENDANCE_MANAGE)
    ),
):
    query = db.query(Attendance).join(
        Member,
        (Member.id == Attendance.member_id)
        & (Member.gym_id == Attendance.gym_id),
    ).filter(
        Attendance.gym_id == gym_id
    )

    if current_user.get("role") == "trainer":
        query = query.filter(
            Member.trainer_user_id == current_user["user"].id
        )

    return query.order_by(Attendance.check_in.desc()).all()


# GET ATTENDANCE BY ID
@router.get(
    "/{attendance_id}",
    response_model=AttendanceResponse,
)
def get_attendance(
    attendance_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_any_permissions(Permission.ATTENDANCE_READ, Permission.ATTENDANCE_MANAGE)
    ),
):
    query = db.query(Attendance).join(
        Member,
        (Member.id == Attendance.member_id)
        & (Member.gym_id == Attendance.gym_id),
    ).filter(
        Attendance.id == attendance_id,
        Attendance.gym_id == gym_id,
    )

    if current_user.get("role") == "trainer":
        query = query.filter(
            Member.trainer_user_id == current_user["user"].id
        )

    attendance = query.first()

    if not attendance:
        raise HTTPException(
            status_code=404,
            detail="Attendance record not found",
        )

    return attendance
