from datetime import datetime, timezone
from uuid import UUID

import pytest
from sqlalchemy import select

from app.core.security import create_access_token
from app.models import AuditLog, Expense, GymUser, User


pytestmark = pytest.mark.db


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _request(client, method: str, path: str, token: str, payload=None):
    request_method = getattr(client, method)
    if payload is None:
        return request_method(path, headers=_auth(token))
    return request_method(path, headers=_auth(token), json=payload)


def _register_owner(client, *, gym_name: str, email: str) -> str:
    response = client.post(
        "/auth/register",
        json={
            "gym_name": gym_name,
            "full_name": f"{gym_name} Owner",
            "email": email,
            "password": "OwnerPass123!",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def _create_staff(client, owner_token: str, *, email: str, role: str) -> str:
    response = client.post(
        "/staff/",
        headers=_auth(owner_token),
        json={
            "full_name": f"{role.title()} User",
            "email": email,
            "password": "StaffPass123!",
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/auth/login",
        data={"username": email, "password": "StaffPass123!"},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def _create_expense(client, token: str, *, title: str = "Monthly utilities"):
    response = client.post(
        "/expenses/",
        headers=_auth(token),
        json={
            "title": title,
            "category": "Utilities",
            "amount": "125.50",
            "description": "Electricity bill",
            "expense_date": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _user_id(db_session, email: str) -> UUID:
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user.id


def _audit_rows(db_session, expense_id: str) -> list[AuditLog]:
    return list(
        db_session.scalars(
            select(AuditLog)
            .where(
                AuditLog.entity_type == "expense",
                AuditLog.entity_id == expense_id,
            )
            .order_by(AuditLog.created_at)
        ).all()
    )


def test_expense_role_permissions_and_audit_trail(client, db_session):
    owner_email = "owner@expense-security.com"
    manager_email = "manager@expense-security.com"
    receptionist_email = "reception@expense-security.com"
    owner_token = _register_owner(
        client, gym_name="Expense Security Gym", email=owner_email
    )
    manager_token = _create_staff(
        client, owner_token, email=manager_email, role="manager"
    )
    receptionist_token = _create_staff(
        client, owner_token, email=receptionist_email, role="receptionist"
    )

    expense = _create_expense(client, manager_token)
    expense_id = expense["id"]
    gym_id = UUID(expense["gym_id"])
    owner_id = _user_id(db_session, owner_email)
    manager_id = _user_id(db_session, manager_email)
    assert expense["created_by"] == str(manager_id)
    assert db_session.scalar(
        select(GymUser.id).where(
            GymUser.user_id == manager_id,
            GymUser.gym_id == gym_id,
            GymUser.is_active.is_(True),
        )
    ) is not None

    updated = client.patch(
        f"/expenses/{expense_id}",
        headers=_auth(manager_token),
        json={"title": "Updated utilities", "amount": "130.00"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "Updated utilities"

    for method, path, payload in (
        ("get", "/expenses/", None),
        ("post", "/expenses/", {
            "title": "Reception expense",
            "category": "Utilities",
            "amount": "10.00",
            "expense_date": datetime.now(timezone.utc).isoformat(),
        }),
        ("patch", f"/expenses/{expense_id}", {"title": "Reception edit"}),
        ("post", f"/expenses/{expense_id}/approve", None),
        ("post", f"/expenses/{expense_id}/reject", None),
        ("delete", f"/expenses/{expense_id}", None),
    ):
        response = _request(client, method, path, receptionist_token, payload)
        assert response.status_code == 403

    for path in (f"/expenses/{expense_id}/approve", f"/expenses/{expense_id}/reject"):
        assert client.post(path, headers=_auth(manager_token)).status_code == 403
    assert client.delete(f"/expenses/{expense_id}", headers=_auth(manager_token)).status_code == 403
    unchanged = db_session.get(Expense, UUID(expense_id))
    assert unchanged is not None
    assert unchanged.status == "pending"
    assert unchanged.approved_by is None and unchanged.deleted_by is None

    approved = client.post(
        f"/expenses/{expense_id}/approve", headers=_auth(owner_token)
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_by"] == str(owner_id)

    manager_edit = client.patch(
        f"/expenses/{expense_id}",
        headers=_auth(manager_token),
        json={"title": "Manager changed approved expense"},
    )
    assert manager_edit.status_code == 403

    owner_edit = client.patch(
        f"/expenses/{expense_id}",
        headers=_auth(owner_token),
        json={"description": "Owner correction"},
    )
    assert owner_edit.status_code == 200, owner_edit.text

    deleted = client.delete(f"/expenses/{expense_id}", headers=_auth(owner_token))
    assert deleted.status_code == 200
    assert client.get(f"/expenses/{expense_id}", headers=_auth(owner_token)).status_code == 404
    listed_expenses = client.get("/expenses/", headers=_auth(owner_token)).json()
    assert all(item["id"] != expense_id for item in listed_expenses)

    db_session.expire_all()
    stored = db_session.get(Expense, UUID(expense_id))
    assert stored is not None
    assert stored.is_deleted is True
    assert stored.deleted_by == owner_id
    assert stored.gym_id == gym_id

    rows = _audit_rows(db_session, expense_id)
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {
        "EXPENSE_CREATED",
        "EXPENSE_UPDATED",
        "EXPENSE_APPROVED",
        "EXPENSE_DELETED",
    }
    assert by_action["EXPENSE_CREATED"].user_id == manager_id
    assert by_action["EXPENSE_UPDATED"].user_id == owner_id
    assert by_action["EXPENSE_APPROVED"].user_id == owner_id
    assert by_action["EXPENSE_DELETED"].user_id == owner_id
    assert all(row.gym_id == gym_id and row.entity_id == expense_id for row in rows)
    update_logs = [row for row in rows if row.action == "EXPENSE_UPDATED"]
    assert any(row.changes["title"] == {
        "old": "Monthly utilities",
        "new": "Updated utilities",
    } for row in update_logs)
    assert any(row.changes.get("description") == {
        "old": "Electricity bill",
        "new": "Owner correction",
    } for row in update_logs)
    assert by_action["EXPENSE_APPROVED"].changes["status"] == {
        "old": "pending",
        "new": "approved",
    }
    assert by_action["EXPENSE_DELETED"].changes["is_deleted"] == {
        "old": False,
        "new": True,
    }


def test_only_pending_expenses_can_be_approved_or_rejected(client, db_session):
    owner_email = "owner@expense-transitions.com"
    owner_token = _register_owner(
        client, gym_name="Expense Transition Gym", email=owner_email
    )
    owner_id = _user_id(db_session, owner_email)

    approved_expense = _create_expense(client, owner_token, title="Approved expense")
    approved_id = approved_expense["id"]
    first_approval = client.post(
        f"/expenses/{approved_id}/approve", headers=_auth(owner_token)
    )
    assert first_approval.status_code == 200, first_approval.text
    assert client.post(
        f"/expenses/{approved_id}/approve", headers=_auth(owner_token)
    ).status_code == 409
    assert client.post(
        f"/expenses/{approved_id}/reject", headers=_auth(owner_token)
    ).status_code == 409

    rejected_expense = _create_expense(client, owner_token, title="Rejected expense")
    rejected_id = rejected_expense["id"]
    first_rejection = client.post(
        f"/expenses/{rejected_id}/reject", headers=_auth(owner_token)
    )
    assert first_rejection.status_code == 200, first_rejection.text
    assert first_rejection.json()["approved_by"] is None
    assert first_rejection.json()["approved_at"] is None
    assert client.post(
        f"/expenses/{rejected_id}/reject", headers=_auth(owner_token)
    ).status_code == 409
    assert client.post(
        f"/expenses/{rejected_id}/approve", headers=_auth(owner_token)
    ).status_code == 409

    approved = db_session.get(Expense, UUID(approved_id))
    rejected = db_session.get(Expense, UUID(rejected_id))
    assert approved is not None and approved.status == "approved"
    assert approved.approved_by == owner_id
    assert rejected is not None and rejected.status == "rejected"
    assert rejected.approved_by is None

    rejection_logs = _audit_rows(db_session, rejected_id)
    rejection_log = next(row for row in rejection_logs if row.action == "EXPENSE_REJECTED")
    assert rejection_log.user_id == owner_id
    assert rejection_log.gym_id == UUID(rejected_expense["gym_id"])
    assert rejection_log.changes["status"] == {"old": "pending", "new": "rejected"}


def test_cross_gym_expense_and_actor_reference_attempts_are_denied(client, db_session):
    gym_a_email = "owner@expense-gym-a.com"
    gym_b_email = "owner@expense-gym-b.com"
    gym_a_token = _register_owner(client, gym_name="Expense Gym A", email=gym_a_email)
    gym_b_token = _register_owner(client, gym_name="Expense Gym B", email=gym_b_email)
    gym_b_user_id = _user_id(db_session, gym_b_email)
    expense = _create_expense(client, gym_a_token)
    expense_id = expense["id"]
    gym_a_id = UUID(expense["gym_id"])

    for method, path, payload in (
        ("get", f"/expenses/{expense_id}", None),
        ("patch", f"/expenses/{expense_id}", {"title": "Cross gym edit"}),
        ("post", f"/expenses/{expense_id}/approve", None),
        ("post", f"/expenses/{expense_id}/reject", None),
        ("delete", f"/expenses/{expense_id}", None),
    ):
        response = _request(client, method, path, gym_b_token, payload)
        assert response.status_code == 404

    forged_creator = client.post(
        "/expenses/",
        headers=_auth(gym_a_token),
        json={
            "title": "Forged creator",
            "category": "Utilities",
            "amount": "12.00",
            "expense_date": datetime.now(timezone.utc).isoformat(),
            "created_by": str(gym_b_user_id),
        },
    )
    assert forged_creator.status_code == 422

    protected_patch = client.patch(
        f"/expenses/{expense_id}",
        headers=_auth(gym_a_token),
        json={
            "status": "approved",
            "gym_id": str(UUID(int=0)),
            "created_by": str(gym_b_user_id),
            "approved_by": str(gym_b_user_id),
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "is_deleted": True,
            "deleted_by": str(gym_b_user_id),
            "deleted_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert protected_patch.status_code == 422

    forged_context_token = create_access_token(
        {
            "sub": str(gym_b_user_id),
            "gym_id": str(gym_a_id),
            "auth_scope": "gym",
            "role": "owner",
        }
    )
    forged_approval = client.post(
        f"/expenses/{expense_id}/approve", headers=_auth(forged_context_token)
    )
    assert forged_approval.status_code == 401

    stored = db_session.get(Expense, UUID(expense_id))
    assert stored is not None
    assert stored.gym_id == gym_a_id
    assert stored.created_by != gym_b_user_id
    assert stored.approved_by is None
    assert stored.deleted_by is None
    assert stored.status == "pending"
    assert len(_audit_rows(db_session, expense_id)) == 1

