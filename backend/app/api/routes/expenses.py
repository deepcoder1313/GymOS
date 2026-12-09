from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.audit import build_field_diff, record_audit_log
from app.core.dependencies import get_current_gym_id
from app.core.permissions import GymRole, Permission, require_permissions
from app.db.database import get_db
from app.models import Expense, GymUser
from app.schemas.expense import (
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
)

router = APIRouter(
    prefix="/expenses",
    tags=["Expenses"],
)


def require_owner_expense_approval(
    current_user: dict = Depends(require_permissions(Permission.EXPENSES_APPROVE)),
):
    if current_user.get("role") != GymRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only gym owners may approve or reject expenses",
        )
    return current_user


def _require_gym_actor(db: Session, gym_id: UUID, current_user: dict) -> UUID:
    user_id = current_user["user"].id
    membership = db.query(GymUser.id).filter(
        GymUser.user_id == user_id,
        GymUser.gym_id == gym_id,
        GymUser.is_active.is_(True),
    ).first()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The acting user is not an active member of this gym",
        )
    return user_id


@router.post(
    "/",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_expense(
    data: ExpenseCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.EXPENSES_CREATE)),
):
    actor_id = _require_gym_actor(db, gym_id, current_user)
    expense = Expense(
        gym_id=gym_id,
        title=data.title,
        category=data.category,
        amount=data.amount,
        description=data.description,
        expense_date=data.expense_date,
        status="pending",
        created_by=actor_id,
    )

    db.add(expense)
    db.flush()

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=actor_id,
        action="EXPENSE_CREATED",
        entity_type="expense",
        entity_id=expense.id,
        description=f"Created expense: {expense.title}",
        changes={
            "title": expense.title,
            "category": expense.category,
            "amount": expense.amount,
            "description": expense.description,
            "expense_date": expense.expense_date,
            "status": expense.status,
        },
    )

    db.commit()
    db.refresh(expense)

    return expense


@router.get(
    "/",
    response_model=list[ExpenseResponse],
)
def list_expenses(
    category: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.EXPENSES_READ)),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="Start date cannot be after end date",
        )

    query = db.query(Expense).filter(
        Expense.gym_id == gym_id,
        Expense.is_deleted.is_(False),
    )

    if category:
        query = query.filter(
            Expense.category.ilike(category)
        )

    if start_date:
        query = query.filter(
            Expense.expense_date >= start_date
        )

    if end_date:
        query = query.filter(
            Expense.expense_date <= end_date
        )

    return query.order_by(
        Expense.expense_date.desc()
    ).all()


@router.get(
    "/{expense_id}",
    response_model=ExpenseResponse,
)
def get_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.EXPENSES_READ)),
):
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
        Expense.is_deleted.is_(False),
    ).first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    return expense


@router.patch(
    "/{expense_id}",
    response_model=ExpenseResponse,
)
def update_expense(
    expense_id: UUID,
    data: ExpenseUpdate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.EXPENSES_UPDATE)),
):
    actor_id = _require_gym_actor(db, gym_id, current_user)
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
        Expense.is_deleted.is_(False),
    ).first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    if expense.status == "approved" and current_user["role"] != GymRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Managers cannot edit an approved expense",
        )

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No update data provided",
        )

    old_values = {
        field: getattr(expense, field)
        for field in update_data
    }

    for field, value in update_data.items():
        if value is None and field != "description":
            raise HTTPException(
                status_code=400,
                detail=f"{field} cannot be null",
            )

        setattr(expense, field, value)

    diff = build_field_diff(old_values, update_data)

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=actor_id,
        action="EXPENSE_UPDATED",
        entity_type="expense",
        entity_id=expense.id,
        description=f"Updated expense: {expense.title}",
        changes=diff or None,
    )

    db.commit()
    db.refresh(expense)

    return expense


@router.post(
    "/{expense_id}/approve",
    response_model=ExpenseResponse,
)
def approve_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_owner_expense_approval),
):
    actor_id = _require_gym_actor(db, gym_id, current_user)
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
        Expense.is_deleted.is_(False),
    ).with_for_update().first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    if expense.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot approve an expense with status '{expense.status}'",
        )

    old_status = expense.status
    expense.status = "approved"
    approved_at = datetime.now(timezone.utc)
    expense.approved_by = actor_id
    expense.approved_at = approved_at

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=actor_id,
        action="EXPENSE_APPROVED",
        entity_type="expense",
        entity_id=expense.id,
        description=f"Approved expense: {expense.title}",
        changes={
            "status": {"old": old_status, "new": "approved"},
            "approved_by": {"old": None, "new": actor_id},
            "approved_at": {"old": None, "new": approved_at},
        },
    )

    db.commit()
    db.refresh(expense)
    return expense


@router.post(
    "/{expense_id}/reject",
    response_model=ExpenseResponse,
)
def reject_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_owner_expense_approval),
):
    actor_id = _require_gym_actor(db, gym_id, current_user)
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
        Expense.is_deleted.is_(False),
    ).with_for_update().first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    if expense.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject an expense with status '{expense.status}'",
        )

    old_status = expense.status
    expense.status = "rejected"

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=actor_id,
        action="EXPENSE_REJECTED",
        entity_type="expense",
        entity_id=expense.id,
        description=f"Rejected expense: {expense.title}",
        changes={"status": {"old": old_status, "new": "rejected"}},
    )

    db.commit()
    db.refresh(expense)
    return expense


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.EXPENSES_DELETE)),
):
    actor_id = _require_gym_actor(db, gym_id, current_user)
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
        Expense.is_deleted.is_(False),
    ).first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    expense.is_deleted = True
    expense.deleted_by = actor_id
    deleted_at = datetime.now(timezone.utc)
    expense.deleted_at = deleted_at

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=actor_id,
        action="EXPENSE_DELETED",
        entity_type="expense",
        entity_id=expense.id,
        description=f"Soft-deleted expense: {expense.title}",
        changes={
            "is_deleted": {"old": False, "new": True},
            "deleted_by": {"old": None, "new": actor_id},
            "deleted_at": {"old": None, "new": deleted_at},
        },
    )

    db.commit()
    return {"message": "Expense deleted successfully"}
