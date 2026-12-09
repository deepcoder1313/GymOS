
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import Expense, AuditLog
from app.core.dependencies import get_current_gym_id
from app.core.permissions import require_roles
from app.schemas.expense import (
    ExpenseCreate,
    ExpenseUpdate,
    ExpenseResponse,
)

router = APIRouter(
    prefix="/expenses",
    tags=["Expenses"],
)


def create_audit_log(
    db: Session,
    gym_id: UUID,
    user_id: UUID,
    action: str,
    expense_id: UUID,
    description: str,
):
    audit_log = AuditLog(
        gym_id=gym_id,
        user_id=user_id,
        action=action,
        entity_type="expense",
        entity_id=str(expense_id),
        description=description,
    )

    db.add(audit_log)


# CREATE EXPENSE
@router.post(
    "/",
    response_model=ExpenseResponse,
    status_code=201,
)
def create_expense(
    data: ExpenseCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager")
    ),
):
    expense = Expense(
        gym_id=gym_id,
        title=data.title,
        category=data.category,
        amount=data.amount,
        description=data.description,
        expense_date=data.expense_date,
    )

    db.add(expense)
    db.flush()

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="EXPENSE_CREATED",
        expense_id=expense.id,
        description=f"Created expense: {expense.title}",
    )

    db.commit()
    db.refresh(expense)

    return expense


# LIST EXPENSES WITH OPTIONAL FILTERS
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
    current_user: dict = Depends(
        require_roles("gym_owner", "manager")
    ),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="Start date cannot be after end date",
        )

    query = db.query(Expense).filter(
        Expense.gym_id == gym_id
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


# GET EXPENSE BY ID
@router.get(
    "/{expense_id}",
    response_model=ExpenseResponse,
)
def get_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager")
    ),
):
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
    ).first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    return expense


# UPDATE EXPENSE
@router.patch(
    "/{expense_id}",
    response_model=ExpenseResponse,
)
def update_expense(
    expense_id: UUID,
    data: ExpenseUpdate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager")
    ),
):
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.gym_id == gym_id,
    ).first()

    if not expense:
        raise HTTPException(
            status_code=404,
            detail="Expense not found",
        )

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No update data provided",
        )

    for field, value in update_data.items():
        if value is None and field != "description":
            raise HTTPException(
                status_code=400,
                detail=f"{field} cannot be null",
            )

        setattr(expense, field, value)

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="EXPENSE_UPDATED",
        expense_id=expense.id,
        description=f"Updated expense: {expense.title}",
    )

    db.commit()
    db.refresh(expense)

    return expense
