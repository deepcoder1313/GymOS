from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AuditLog


SENSITIVE_AUDIT_KEYS = {
    "password",
    "hashed_password",
    "secret",
    "secret_key",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "api_key",
}


def _serialize_audit_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return sanitize_audit_changes(value)
    if isinstance(value, (list, tuple)):
        return [_serialize_audit_value(item) for item in value]
    return value


def sanitize_audit_changes(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if str(key).lower() in SENSITIVE_AUDIT_KEYS:
            continue
        sanitized[key] = _serialize_audit_value(value)
    return sanitized


def build_field_diff(
    old_values: dict[str, Any],
    new_values: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    diff: dict[str, dict[str, Any]] = {}
    for field, new_val in new_values.items():
        if field.lower() in SENSITIVE_AUDIT_KEYS:
            continue
        old_val = old_values.get(field)
        if old_val != new_val:
            diff[field] = {
                "old": _serialize_audit_value(old_val),
                "new": _serialize_audit_value(new_val),
            }
    return diff


def record_audit_log(
    db: Session,
    *,
    gym_id: UUID,
    user_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | str | None,
    description: str,
    changes: dict[str, Any] | None = None,
) -> AuditLog:
    audit_log = AuditLog(
        gym_id=gym_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        description=description,
        changes=sanitize_audit_changes(changes),
    )
    db.add(audit_log)
    return audit_log
