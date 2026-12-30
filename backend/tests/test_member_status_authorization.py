from uuid import UUID

import pytest
from sqlalchemy import select

from app.core.permissions import GymRole, Permission, ROLE_PERMISSIONS
from app.models import AuditLog, Member


pytestmark = pytest.mark.db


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


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_staff_and_login(client, owner_token: str, *, email: str, role: str) -> str:
    response = client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": f"{role.title()} User",
            "email": email,
            "password": "StaffPass123!",
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    login = client.post("/auth/login", data={"username": email, "password": "StaffPass123!"})
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def _create_member(client, owner_token: str) -> str:
    response = client.post(
        "/members/",
        headers=_auth_header(owner_token),
        json={"full_name": "Status Test Member", "phone": "9876543210"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _member(db_session, member_id: str) -> Member:
    return db_session.scalar(select(Member).where(Member.id == UUID(member_id)))


def test_owner_can_deactivate_and_reactivate_member_with_audit(client, db_session):
    owner_token = _register_owner(client, gym_name="Owner Status Gym", email="owner@status-owner.com")
    member_id = _create_member(client, owner_token)

    deactivated = client.patch(
        f"/members/{member_id}",
        headers=_auth_header(owner_token),
        json={"is_active": False},
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False

    reactivated = client.patch(
        f"/members/{member_id}",
        headers=_auth_header(owner_token),
        json={"is_active": True},
    )
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["is_active"] is True

    actions = set(db_session.scalars(
        select(AuditLog.action).where(AuditLog.entity_id == member_id)
    ).all())
    assert "MEMBER_DEACTIVATED" in actions
    assert "MEMBER_REACTIVATED" in actions


def test_manager_can_change_status_when_permission_is_assigned(client):
    owner_token = _register_owner(client, gym_name="Manager Status Gym", email="owner@status-manager.com")
    manager_token = _create_staff_and_login(
        client, owner_token, email="manager@status-manager.com", role="manager"
    )
    member_id = _create_member(client, owner_token)

    deactivated = client.patch(
        f"/members/{member_id}", headers=_auth_header(manager_token), json={"is_active": False}
    )
    assert deactivated.status_code == 200, deactivated.text
    reactivated = client.patch(
        f"/members/{member_id}", headers=_auth_header(manager_token), json={"is_active": True}
    )
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["is_active"] is True


def test_manager_cannot_change_status_without_permission(client, db_session, monkeypatch):
    owner_token = _register_owner(client, gym_name="Unassigned Status Gym", email="owner@status-unassigned.com")
    manager_token = _create_staff_and_login(
        client, owner_token, email="manager@status-unassigned.com", role="manager"
    )
    member_id = _create_member(client, owner_token)

    original_permissions = ROLE_PERMISSIONS[GymRole.MANAGER.value]
    monkeypatch.setitem(
        ROLE_PERMISSIONS,
        GymRole.MANAGER.value,
        original_permissions - {Permission.MEMBERS_DEACTIVATE},
    )

    denied_deactivation = client.patch(
        f"/members/{member_id}", headers=_auth_header(manager_token), json={"is_active": False}
    )
    assert denied_deactivation.status_code == 403
    assert _member(db_session, member_id).is_active is True

    # Owner moves the member to inactive; the manager still cannot reactivate without the permission.
    owner_deactivation = client.patch(
        f"/members/{member_id}", headers=_auth_header(owner_token), json={"is_active": False}
    )
    assert owner_deactivation.status_code == 200
    denied_reactivation = client.patch(
        f"/members/{member_id}", headers=_auth_header(manager_token), json={"is_active": True}
    )
    assert denied_reactivation.status_code == 403
    assert _member(db_session, member_id).is_active is False


def test_receptionist_can_edit_profile_but_cannot_change_member_status(client, db_session):
    owner_token = _register_owner(client, gym_name="Reception Status Gym", email="owner@status-reception.com")
    receptionist_token = _create_staff_and_login(
        client, owner_token, email="reception@status-reception.com", role="receptionist"
    )
    member_id = _create_member(client, owner_token)

    profile_update = client.patch(
        f"/members/{member_id}",
        headers=_auth_header(receptionist_token),
        json={"full_name": "Updated By Reception"},
    )
    assert profile_update.status_code == 200, profile_update.text
    assert profile_update.json()["full_name"] == "Updated By Reception"
    assert profile_update.json()["is_active"] is True

    denied_deactivation = client.patch(
        f"/members/{member_id}",
        headers=_auth_header(receptionist_token),
        json={"is_active": False},
    )
    assert denied_deactivation.status_code == 403
    assert _member(db_session, member_id).is_active is True

    owner_deactivation = client.patch(
        f"/members/{member_id}",
        headers=_auth_header(owner_token),
        json={"is_active": False},
    )
    assert owner_deactivation.status_code == 200
    denied_reactivation = client.patch(
        f"/members/{member_id}",
        headers=_auth_header(receptionist_token),
        json={"is_active": True},
    )
    assert denied_reactivation.status_code == 403
    assert _member(db_session, member_id).is_active is False


def test_gym_cannot_change_another_gyms_member_status(client, db_session):
    gym_a_owner = _register_owner(client, gym_name="Gym A Status", email="owner@gym-a-status.com")
    gym_b_owner = _register_owner(client, gym_name="Gym B Status", email="owner@gym-b-status.com")
    gym_b_member_id = _create_member(client, gym_b_owner)

    response = client.patch(
        f"/members/{gym_b_member_id}",
        headers=_auth_header(gym_a_owner),
        json={"is_active": False},
    )
    assert response.status_code == 404
    assert _member(db_session, gym_b_member_id).is_active is True


def test_missing_or_invalid_authorization_does_not_change_member(client, db_session):
    owner_token = _register_owner(client, gym_name="Invalid Auth Status", email="owner@status-invalid-auth.com")
    member_id = _create_member(client, owner_token)

    missing_auth = client.patch(f"/members/{member_id}", json={"is_active": False})
    invalid_auth = client.patch(
        f"/members/{member_id}",
        headers=_auth_header("not-a-valid-token"),
        json={"is_active": False},
    )
    assert missing_auth.status_code == 401
    assert invalid_auth.status_code == 401
    assert _member(db_session, member_id).is_active is True


def test_existing_delete_endpoint_still_soft_deactivates_member(client, db_session):
    owner_token = _register_owner(client, gym_name="Soft Deactivate Gym", email="owner@status-soft-delete.com")
    member_id = _create_member(client, owner_token)

    response = client.delete(f"/members/{member_id}", headers=_auth_header(owner_token))

    assert response.status_code == 200
    assert response.json()["message"] == "Member deactivated successfully"
    assert _member(db_session, member_id).is_active is False
