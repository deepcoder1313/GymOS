from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_gym_id
from app.core.permissions import Permission, require_permissions
from app.db.database import get_db
from app.models import Expense, Payment

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)


class FinancialReportResponse(BaseModel):
    gym_id: UUID
    total_completed_payments: Decimal
    total_refunded_payments: Decimal
    total_approved_expenses: Decimal
    total_pending_expenses: Decimal
    net_cashflow: Decimal


@router.get("/financial", response_model=FinancialReportResponse)
def get_financial_report(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.FINANCIAL_REPORTS_UNRESTRICTED)
    ),
):
    completed_payments = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.gym_id == gym_id,
            Payment.status == "completed",
        )
    )
    refunded_payments = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.gym_id == gym_id,
            Payment.status == "refunded",
        )
    )
    approved_expenses = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.gym_id == gym_id,
            Expense.is_deleted.is_(False),
            Expense.status == "approved",
        )
    )
    pending_expenses = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.gym_id == gym_id,
            Expense.is_deleted.is_(False),
            Expense.status == "pending",
        )
    )

    total_completed = Decimal(completed_payments or 0)
    total_refunded = Decimal(refunded_payments or 0)
    total_approved = Decimal(approved_expenses or 0)
    total_pending = Decimal(pending_expenses or 0)

    return FinancialReportResponse(
        gym_id=gym_id,
        total_completed_payments=total_completed,
        total_refunded_payments=total_refunded,
        total_approved_expenses=total_approved,
        total_pending_expenses=total_pending,
        net_cashflow=total_completed - total_refunded - total_approved,
    )
