from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.config import settings
from app.core.dependencies import get_current_gym_id
from app.core.permissions import Permission, require_permissions
from app.core.security import create_access_token, hash_password
from app.db.context_signing import (
    sign_trainer_otp_rollback,
    sign_trainer_otp_send,
    sign_trainer_otp_verify,
)
from app.db.database import (
    assert_platform_trainer_onboarding_binding,
    get_db,
    get_platform_db,
    set_platform_trainer_onboarding_context,
)
from app.models import GymUser, TrainerInvitation, User
from app.schemas.trainer_onboarding import (
    TrainerActivationResponse,
    TrainerInvitationCreate,
    TrainerInvitationCreated,
    TrainerInvitationSummary,
    TrainerOTPRequested,
    TrainerOTPVerify,
)
from app.services.otp_delivery import OTPDeliveryError, send_otp

router = APIRouter(prefix="/trainer-onboarding", tags=["Trainer onboarding"])
INVITATION_TTL = timedelta(minutes=15)
OTP_TTL = timedelta(minutes=5)
OTP_RESEND_COOLDOWN_SECONDS = 60
MAX_OTP_ATTEMPTS = 5
MAX_OTP_SENDS = 3
_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _to_epoch_us(value: datetime) -> int:
    utc_value = value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return (utc_value - _UNIX_EPOCH) // timedelta(microseconds=1)


def _digest_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _digest_otp(gym_id: UUID, token_hash: str, otp: str) -> str:
    message = f"gymos-trainer-otp-v1:{gym_id}:{token_hash}:{otp}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _invitation_status(invitation: TrainerInvitation, now: datetime) -> str:
    if invitation.consumed_at is not None:
        return "consumed"
    if invitation.revoked_at is not None:
        return "revoked"
    if invitation.expires_at <= now:
        return "expired"
    return "pending"


@router.get("/invitations", response_model=list[TrainerInvitationSummary])
def list_trainer_invitations(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_READ)),
):
    invitations = db.scalars(
        select(TrainerInvitation)
        .where(TrainerInvitation.gym_id == gym_id)
        .order_by(TrainerInvitation.created_at.desc())
    ).all()
    now = datetime.now(timezone.utc)
    return [
        TrainerInvitationSummary(
            id=item.id,
            gym_id=item.gym_id,
            full_name=item.full_name,
            email=item.email,
            phone=item.phone,
            status=_invitation_status(item, now),
            expires_at=item.expires_at,
            consumed_at=item.consumed_at,
            revoked_at=item.revoked_at,
            otp_sent_at=item.otp_sent_at,
            otp_send_count=item.otp_send_count,
            created_at=item.created_at,
        )
        for item in invitations
    ]


@router.post(
    "/invitations",
    response_model=TrainerInvitationCreated,
    status_code=status.HTTP_201_CREATED,
)
def create_trainer_invitation(
    data: TrainerInvitationCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_CREATE)),
):
    if not settings.GYMOS_PUBLIC_URL:
        raise HTTPException(
            status_code=503,
            detail="GYMOS_PUBLIC_URL must be configured before Trainer invitations can be created",
        )

    email = str(data.email).strip().lower()
    phone = data.phone.strip()
    now = datetime.now(timezone.utc)

    # Serialize invitation creation for this gym/email pair.
    # The transaction-level lock is released automatically on commit/rollback.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"{gym_id}:{email}"},
    )

    existing_gym_member = db.scalar(
        select(GymUser.id)
        .join(User, User.id == GymUser.user_id)
        .where(
            GymUser.gym_id == gym_id,
            func.lower(User.email) == email,
        )
        .limit(1)
    )
    if existing_gym_member:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists in this gym",
        )

    existing = db.scalar(
        select(TrainerInvitation)
        .where(
            TrainerInvitation.gym_id == gym_id,
            func.lower(TrainerInvitation.email) == email,
            TrainerInvitation.consumed_at.is_(None),
            TrainerInvitation.revoked_at.is_(None),
            TrainerInvitation.expires_at > now,
        )
        .with_for_update()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="An active invitation already exists for this email",
        )

    raw_token = secrets.token_urlsafe(32)
    invitation = TrainerInvitation(
        id=uuid4(),
        gym_id=gym_id,
        full_name=data.full_name.strip(),
        email=email,
        phone=phone,
        token_hash=_digest_token(raw_token),
        expires_at=now + INVITATION_TTL,
        created_by_user_id=current_user["user"].id,
    )
    db.add(invitation)
    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="TRAINER_INVITATION_CREATED",
        entity_type="trainer_invitation",
        entity_id=invitation.id,
        description=f"Created Trainer invitation for {email}",
        changes={"email": email, "full_name": invitation.full_name, "expires_in_minutes": 15},
    )
    db.commit()

    base_url = settings.GYMOS_PUBLIC_URL.rstrip("/")
    activation_url = f"{base_url}/trainer/activate/{gym_id}/{raw_token}"
    return TrainerInvitationCreated(id=invitation.id, activation_url=activation_url)


@router.post("/{gym_id}/{token}/send-otp", response_model=TrainerOTPRequested)
def request_trainer_otp(
    gym_id: UUID,
    token: str,
    db: Session = Depends(get_platform_db),
):
    if not token or len(token) > 256:
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")

    token_hash = _digest_token(token)
    otp = f"{secrets.randbelow(1_000_000):06d}"
    otp_hash = _digest_otp(gym_id, token_hash, otp)
    now = datetime.now(timezone.utc)
    otp_expires_at = now + OTP_TTL
    now_us = _to_epoch_us(now)
    otp_expires_us = _to_epoch_us(otp_expires_at)

    backend_pid, transaction_id = set_platform_trainer_onboarding_context(
        db, gym_id=gym_id, token_hash=token_hash
    )
    assert_platform_trainer_onboarding_binding(
        db, gym_id=gym_id, token_hash=token_hash
    )
    nonce, signature = sign_trainer_otp_send(
        gym_id,
        token_hash,
        otp_hash,
        otp_expires_us,
        now_us,
        OTP_RESEND_COOLDOWN_SECONDS,
        MAX_OTP_SENDS,
        MAX_OTP_ATTEMPTS,
        backend_pid=backend_pid,
        transaction_id=transaction_id,
    )

    result = db.execute(
        text(
            "SELECT outcome, invitation_id, email, phone, "
            "prev_otp_hash, prev_otp_expires_us, prev_otp_sent_us, prev_otp_attempts "
            "FROM gymos_private.prepare_trainer_otp_send("
            ":gym_id, :token_hash, :otp_hash, :otp_expires_us, :now_us, "
            ":cooldown_seconds, :max_sends, :max_attempts, "
            ":nonce, :backend_pid, :transaction_id, :signature)"
        ),
        {
            "gym_id": gym_id,
            "token_hash": token_hash,
            "otp_hash": otp_hash,
            "otp_expires_us": otp_expires_us,
            "now_us": now_us,
            "cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
            "max_sends": MAX_OTP_SENDS,
            "max_attempts": MAX_OTP_ATTEMPTS,
            "nonce": nonce,
            "backend_pid": backend_pid,
            "transaction_id": transaction_id,
            "signature": signature,
        },
    ).mappings().one_or_none()

    outcome = result["outcome"] if result else None
    if outcome == "invalid_invitation":
        db.rollback()
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
    if outcome == "gym_inactive":
        db.rollback()
        raise HTTPException(status_code=403, detail="Gym account is inactive")
    if outcome == "too_many_attempts":
        db.rollback()
        raise HTTPException(status_code=429, detail="Too many incorrect verification attempts")
    if outcome == "cooldown":
        db.rollback()
        raise HTTPException(status_code=429, detail="Please wait before requesting another code")
    if outcome == "max_sends":
        db.rollback()
        raise HTTPException(status_code=429, detail="Maximum OTP requests reached for this invitation")
    if outcome != "ok":
        db.rollback()
        raise HTTPException(status_code=403, detail="Onboarding request could not be authorized")

    # Commit persisted OTP state BEFORE external delivery so a delivered code
    # can never be missing from the database.
    db.commit()

    destination = result["email"] if settings.OTP_PROVIDER == "email" else result["phone"]
    try:
        provider = send_otp(destination, otp)
    except OTPDeliveryError as exc:
        try:
            rb_now_us = _to_epoch_us(datetime.now(timezone.utc))
            prev_otp_hash = result["prev_otp_hash"]
            prev_otp_expires_us = result["prev_otp_expires_us"]
            prev_otp_sent_us = result["prev_otp_sent_us"]
            prev_otp_attempts = int(result["prev_otp_attempts"] or 0)

            rb_pid, rb_tx = set_platform_trainer_onboarding_context(
                db, gym_id=gym_id, token_hash=token_hash
            )
            assert_platform_trainer_onboarding_binding(
                db, gym_id=gym_id, token_hash=token_hash
            )
            rb_nonce, rb_sig = sign_trainer_otp_rollback(
                gym_id,
                token_hash,
                otp_hash,
                now_us,
                prev_otp_hash,
                prev_otp_expires_us,
                prev_otp_sent_us,
                prev_otp_attempts,
                rb_now_us,
                backend_pid=rb_pid,
                transaction_id=rb_tx,
            )
            db.execute(
                text(
                    "SELECT gymos_private.rollback_trainer_otp_send("
                    ":gym_id, :token_hash, :expected_otp_hash, :expected_otp_sent_us, "
                    ":prev_otp_hash, :prev_otp_expires_us, :prev_otp_sent_us, :prev_otp_attempts, "
                    ":now_us, :nonce, :backend_pid, :transaction_id, :signature)"
                ),
                {
                    "gym_id": gym_id,
                    "token_hash": token_hash,
                    "expected_otp_hash": otp_hash,
                    "expected_otp_sent_us": now_us,
                    "prev_otp_hash": prev_otp_hash,
                    "prev_otp_expires_us": prev_otp_expires_us,
                    "prev_otp_sent_us": prev_otp_sent_us,
                    "prev_otp_attempts": prev_otp_attempts,
                    "now_us": rb_now_us,
                    "nonce": rb_nonce,
                    "backend_pid": rb_pid,
                    "transaction_id": rb_tx,
                    "signature": rb_sig,
                },
            )
            db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(status_code=503, detail="Unable to deliver verification code. Please try again later.") from exc

    return TrainerOTPRequested(
        message="Verification code sent. Check your registered email or phone.",
        provider=provider,
    )


@router.post("/{gym_id}/{token}/verify", response_model=TrainerActivationResponse)
def verify_trainer_otp(
    gym_id: UUID,
    token: str,
    data: TrainerOTPVerify,
    db: Session = Depends(get_platform_db),
):
    if not token or len(token) > 256:
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")

    token_hash = _digest_token(token)
    candidate_otp_hash = _digest_otp(gym_id, token_hash, data.otp)
    new_user_id = uuid4()
    hashed_password = hash_password(secrets.token_urlsafe(48))
    now_us = _to_epoch_us(datetime.now(timezone.utc))

    backend_pid, transaction_id = set_platform_trainer_onboarding_context(
        db, gym_id=gym_id, token_hash=token_hash
    )
    assert_platform_trainer_onboarding_binding(
        db, gym_id=gym_id, token_hash=token_hash
    )
    nonce, signature = sign_trainer_otp_verify(
        gym_id,
        token_hash,
        candidate_otp_hash,
        new_user_id,
        hashed_password,
        now_us,
        MAX_OTP_ATTEMPTS,
        backend_pid=backend_pid,
        transaction_id=transaction_id,
    )

    result = db.execute(
        text(
            "SELECT outcome, activated_user_id "
            "FROM gymos_private.verify_trainer_otp_and_activate("
            ":gym_id, :token_hash, :candidate_otp_hash, :new_user_id, "
            ":hashed_password, :now_us, :max_attempts, "
            ":nonce, :backend_pid, :transaction_id, :signature)"
        ),
        {
            "gym_id": gym_id,
            "token_hash": token_hash,
            "candidate_otp_hash": candidate_otp_hash,
            "new_user_id": new_user_id,
            "hashed_password": hashed_password,
            "now_us": now_us,
            "max_attempts": MAX_OTP_ATTEMPTS,
            "nonce": nonce,
            "backend_pid": backend_pid,
            "transaction_id": transaction_id,
            "signature": signature,
        },
    ).mappings().one_or_none()

    outcome = result["outcome"] if result else None
    if outcome == "invalid_invitation":
        db.rollback()
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
    if outcome == "gym_inactive":
        db.rollback()
        raise HTTPException(status_code=403, detail="Gym account is inactive")
    if outcome == "too_many_attempts":
        db.rollback()
        raise HTTPException(status_code=429, detail="Too many incorrect verification attempts")
    if outcome == "otp_expired":
        db.rollback()
        raise HTTPException(status_code=400, detail="Request a new verification code")
    if outcome == "invalid_otp":
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid verification code")
    if outcome == "email_conflict":
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This email is already registered. Ask the Gym Admin to resolve the existing account.",
        )
    if outcome != "activated":
        db.rollback()
        raise HTTPException(status_code=403, detail="Onboarding request could not be authorized")

    db.commit()

    access_token = create_access_token(
        {
            "sub": str(result["activated_user_id"]),
            "gym_id": str(gym_id),
            "auth_scope": "gym",
            "role": "trainer",
        },
        expires_delta=timedelta(minutes=30),
    )
    return TrainerActivationResponse(access_token=access_token)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_trainer_invitation(
    invitation_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(require_permissions(Permission.STAFF_CREATE)),
):
    invitation = db.scalar(
        select(TrainerInvitation)
        .where(
            TrainerInvitation.id == invitation_id,
            TrainerInvitation.gym_id == gym_id,
            TrainerInvitation.consumed_at.is_(None),
            TrainerInvitation.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if invitation is None:
        raise HTTPException(status_code=404, detail="Active invitation not found")

    invitation.revoked_at = datetime.now(timezone.utc)
    invitation.otp_hash = None
    invitation.otp_expires_at = None
    record_audit_log(
        db=db,
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="TRAINER_INVITATION_REVOKED",
        entity_type="trainer_invitation",
        entity_id=invitation.id,
        description=f"Revoked Trainer invitation for {invitation.email}",
        changes={"email": invitation.email},
    )
    db.commit()
