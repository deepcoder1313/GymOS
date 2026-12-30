"""Cryptographic signatures for RLS context and single-account login lookup."""

import hashlib
import hmac
import re
import secrets
from uuid import UUID

from app.core.config import settings


def _sign(payload: str) -> str:
    key = settings.DATABASE_CONTEXT_SIGNING_KEY.encode("utf-8")
    if len(key) < 32:
        raise RuntimeError("DATABASE_CONTEXT_SIGNING_KEY must contain at least 32 bytes")
    return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _nonce(value: str | None) -> str:
    selected = value or secrets.token_urlsafe(24)
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", selected):
        raise ValueError("Security context nonce has an invalid format")
    return selected


def canonicalize_auth_lookup_identity(email: str) -> str:
    """Canonicalize the login lookup identity identically for binding/signing."""
    if not isinstance(email, str):
        raise ValueError(
            "Authentication lookup identity must be a non-empty string"
        )
    canonical = email.strip().lower()
    if not canonical:
        raise ValueError(
            "Authentication lookup identity must be a non-empty string"
        )
    return canonical


def auth_lookup_identity_digest(email: str) -> str:
    """Return a keyed, domain-separated digest without storing the raw email."""
    canonical = canonicalize_auth_lookup_identity(email)
    return _sign("auth-lookup-identity-v1|" + canonical)


def sign_tenant_context(
    gym_id: UUID | str,
    user_id: UUID | str,
    user_role: str | None,
    creating_user_id: UUID | str | None,
    backend_pid: int,
    transaction_id: str,
    *,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    claims = (
        str(gym_id),
        str(user_id),
        user_role or "",
        str(creating_user_id) if creating_user_id else "",
        str(backend_pid),
        transaction_id,
        nonce,
    )
    if any("|" in claim for claim in claims):
        raise ValueError("Tenant context claims contain an invalid delimiter")
    payload = "tenant-v1|" + "|".join(claims)
    return nonce, _sign(payload)


def sign_auth_lookup(
    email: str,
    *,
    backend_pid: int,
    transaction_id: str,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    # Hex encoding makes the email field unambiguous in the database verifier.
    email_hex = canonicalize_auth_lookup_identity(email).encode("utf-8").hex()
    payload = f"auth-v1|{email_hex}|{nonce}|{backend_pid}|{transaction_id}"
    return nonce, _sign(payload)


def sign_platform_context(
    user_id: UUID | str,
    backend_pid: int,
    transaction_id: str,
    *,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    payload = (
        f"platform-v1|{user_id}|{backend_pid}|{transaction_id}|{nonce}"
    )
    return nonce, _sign(payload)


def sign_platform_registration(
    gym_id: UUID | str,
    user_id: UUID | str,
    backend_pid: int,
    transaction_id: str,
    *,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    payload = (
        f"platform-registration-v1|{gym_id}|{user_id}|{backend_pid}|"
        f"{transaction_id}|{nonce}"
    )
    return nonce, _sign(payload)


def sign_trainer_otp_send(
    gym_id: UUID | str,
    token_hash: str,
    otp_hash: str,
    otp_expires_us: int,
    now_us: int,
    cooldown_seconds: int,
    max_sends: int,
    max_attempts: int,
    *,
    backend_pid: int,
    transaction_id: str,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    payload = (
        f"trainer-otp-send-v2|{gym_id}|{token_hash}|{otp_hash}|"
        f"{otp_expires_us}|{now_us}|{cooldown_seconds}|{max_sends}|{max_attempts}|"
        f"{nonce}|{backend_pid}|{transaction_id}"
    )
    return nonce, _sign(payload)


def sign_trainer_otp_rollback(
    gym_id: UUID | str,
    token_hash: str,
    expected_otp_hash: str,
    expected_otp_sent_us: int,
    prev_otp_hash: str | None,
    prev_otp_expires_us: int | None,
    prev_otp_sent_us: int | None,
    prev_otp_attempts: int,
    now_us: int,
    *,
    backend_pid: int,
    transaction_id: str,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    payload = (
        f"trainer-otp-rollback-v2|{gym_id}|{token_hash}|{expected_otp_hash}|"
        f"{expected_otp_sent_us}|{prev_otp_hash or ''}|"
        f"{'' if prev_otp_expires_us is None else prev_otp_expires_us}|"
        f"{'' if prev_otp_sent_us is None else prev_otp_sent_us}|"
        f"{prev_otp_attempts}|{now_us}|{nonce}|{backend_pid}|{transaction_id}"
    )
    return nonce, _sign(payload)


def sign_trainer_otp_verify(
    gym_id: UUID | str,
    token_hash: str,
    candidate_otp_hash: str,
    new_user_id: UUID | str,
    hashed_password: str,
    now_us: int,
    max_attempts: int,
    *,
    backend_pid: int,
    transaction_id: str,
    nonce: str | None = None,
) -> tuple[str, str]:
    nonce = _nonce(nonce)
    hashed_password_hex = hashed_password.encode("utf-8").hex()
    payload = (
        f"trainer-otp-verify-v2|{gym_id}|{token_hash}|{candidate_otp_hash}|"
        f"{new_user_id}|{hashed_password_hex}|{now_us}|{max_attempts}|"
        f"{nonce}|{backend_pid}|{transaction_id}"
    )
    return nonce, _sign(payload)
