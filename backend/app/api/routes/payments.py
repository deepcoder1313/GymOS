
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import Member, MemberMembership, Payment, AuditLog
from app.core.dependencies import get_current_gym_id
from app.core.permissions import require_roles
from app.schemas.payment import (
    PaymentCreate,
    PaymentUpdate,
    PaymentResponse,
)

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
)


def create_audit_log(
    db: Session,
    gym_id: UUID,
    user_id: UUID,
    action: str,
    payment_id: UUID,
    description: str,
):
    audit_log = AuditLog(
        gym_id=gym_id,
        user_id=user_id,
        action=action,
        entity_type="payment",
        entity_id=str(payment_id),
        description=description,
    )

    db.add(audit_log)


# CREATE PAYMENT
@router.post(
    "/",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager", "receptionist")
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

    if data.membership_id:
        membership = db.query(MemberMembership).filter(
            MemberMembership.id == data.membership_id,
            MemberMembership.member_id == data.member_id,
            MemberMembership.gym_id == gym_id,
        ).first()

        if not membership:
            raise HTTPException(
                status_code=404,
                detail="Membership not found for this member",
            )

    payment_method = data.payment_method.lower()

    if payment_method not in ["cash", "upi"]:
        raise HTTPException(
            status_code=400,
            detail="Payment method must be cash or upi",
        )

    payment = Payment(
        gym_id=gym_id,
        member_id=data.member_id,
        membership_id=data.membership_id,
        amount=data.amount,
        payment_method=payment_method,
        transaction_reference=data.transaction_reference,
        status="completed",
        notes=data.notes,
    )

    db.add(payment)
    db.flush()

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="PAYMENT_CREATED",
        payment_id=payment.id,
        description=f"Recorded payment of {payment.amount}",
    )

    db.commit()
    db.refresh(payment)

    return payment


# LIST PAYMENTS
@router.get(
    "/",
    response_model=list[PaymentResponse],
)
def list_payments(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager", "receptionist")
    ),
):
    return db.query(Payment).filter(
        Payment.gym_id == gym_id
    ).order_by(Payment.paid_at.desc()).all()


# GET PAYMENT BY ID
@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager", "receptionist")
    ),
):
    payment = db.query(Payment).filter(
        Payment.id == payment_id,
        Payment.gym_id == gym_id,
    ).first()

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    return payment


# UPDATE PAYMENT
@router.patch(
    "/{payment_id}",
    response_model=PaymentResponse,
)
def update_payment(
    payment_id: UUID,
    data: PaymentUpdate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_roles("gym_owner", "manager")
    ),
):
    payment = db.query(Payment).filter(
        Payment.id == payment_id,
        Payment.gym_id == gym_id,
    ).first()

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No update data provided",
        )

    # Protect completed and refunded financial records
    if payment.status in ["completed", "refunded"]:
        protected_fields = {
            "amount",
            "payment_method",
            "transaction_reference",
            "status",
        }

        if protected_fields.intersection(update_data):
            raise HTTPException(
                status_code=409,
                detail="Completed or refunded payments cannot be financially modified",
            )

    if "amount" in update_data:
        if update_data["amount"] is None:
            raise HTTPException(
                status_code=400,
                detail="Amount cannot be null",
            )

    if "payment_method" in update_data:
        method = update_data["payment_method"]

        if method is None or method.lower() not in ["cash", "upi"]:
            raise HTTPException(
                status_code=400,
                detail="Payment method must be cash or upi",
            )

        update_data["payment_method"] = method.lower()

    if "status" in update_data:
        if update_data["status"] not in [
            "completed",
            "pending",
            "failed",
        ]:
            raise HTTPException(
                status_code=400,
                detail="Invalid payment status",
            )

    for field, value in update_data.items():
        setattr(payment, field, value)

    create_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="PAYMENT_UPDATED",
        payment_id=payment.id,
        description=f"Updated payment {payment.id}",
    )

    db.commit()
    db.refresh(payment)

    return payment
