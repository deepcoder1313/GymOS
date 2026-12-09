from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import build_field_diff, record_audit_log
from app.core.dependencies import get_current_gym_id
from app.core.permissions import GymRole, Permission, require_permissions
from app.db.database import get_db
from app.models import Member, MemberMembership, Payment
from app.schemas.payment import (
    PaymentCreate,
    PaymentResponse,
    PaymentUpdate,
)

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
)

MANAGER_ALLOWED_PAYMENT_FIELDS = {
    "payment_method",
    "transaction_reference",
    "notes",
}


@router.post(
    "/",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.PAYMENTS_CREATE)),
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

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="PAYMENT_CREATED",
        entity_type="payment",
        entity_id=payment.id,
        description=f"Recorded payment of {payment.amount}",
        changes={
            "amount": payment.amount,
            "payment_method": payment.payment_method,
            "status": payment.status,
        },
    )

    db.commit()
    db.refresh(payment)

    return payment


@router.get(
    "/",
    response_model=list[PaymentResponse],
)
def list_payments(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.PAYMENTS_READ)),
):
    return db.query(Payment).filter(
        Payment.gym_id == gym_id
    ).order_by(Payment.paid_at.desc()).all()


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.PAYMENTS_READ)),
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
        require_permissions(Permission.PAYMENTS_UPDATE_OPERATIONAL)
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

    role = current_user["role"]

    if role != GymRole.OWNER.value:
        if payment.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Managers can only modify pending payments",
            )
        disallowed = set(update_data) - MANAGER_ALLOWED_PAYMENT_FIELDS
        if disallowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Managers cannot modify payment amounts or status",
            )

    # Protect completed and refunded financial records for owners too,
    # while allowing owners to issue a refund (completed -> refunded).
    if payment.status in ["completed", "refunded"]:
        is_owner_refund = (
            role == GymRole.OWNER.value
            and payment.status == "completed"
            and update_data.get("status") == "refunded"
            and not {"amount", "payment_method", "transaction_reference"}.intersection(update_data)
        )
        if not is_owner_refund:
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
            "refunded",
        ]:
            raise HTTPException(
                status_code=400,
                detail="Invalid payment status",
            )

    old_values = {
        field: getattr(payment, field)
        for field in update_data
    }

    for field, value in update_data.items():
        setattr(payment, field, value)

    diff = build_field_diff(old_values, update_data)
    action = "PAYMENT_REFUNDED" if update_data.get("status") == "refunded" else "PAYMENT_UPDATED"

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action=action,
        entity_type="payment",
        entity_id=payment.id,
        description=f"Updated payment {payment.id}",
        changes=diff or None,
    )

    db.commit()
    db.refresh(payment)

    return payment


@router.post(
    "/{payment_id}/refund",
    response_model=PaymentResponse,
)
def refund_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.PAYMENTS_REFUND)),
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

    if payment.status == "refunded":
        raise HTTPException(
            status_code=409,
            detail="Payment is already refunded",
        )

    if payment.status != "completed":
        raise HTTPException(
            status_code=409,
            detail="Only completed payments can be refunded",
        )

    old_status = payment.status
    payment.status = "refunded"

    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="PAYMENT_REFUNDED",
        entity_type="payment",
        entity_id=payment.id,
        description=f"Refunded payment {payment.id}",
        changes={"status": {"old": old_status, "new": "refunded"}},
    )

    db.commit()
    db.refresh(payment)
    return payment
