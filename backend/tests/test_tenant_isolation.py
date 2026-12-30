"""Real PostgreSQL integration coverage for tenant RLS and signed context.

These tests require the approved disposable local test database and current C3
schema. API-only checks are useful, but only these SQL assertions exercise RLS.
They were not executed during the source-only security remediation.
"""

from datetime import datetime, timezone
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db.database import set_tenant_context
from app.models import Member


pytestmark = pytest.mark.db


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _seed_two_gyms(client):
    token_a = client.post(
        "/auth/register",
        json={
            "gym_name": "Gym A",
            "full_name": "Owner A",
            "email": "ownera@gyma.com",
            "password": "PasswordA123!",
        },
    ).json()["access_token"]

    token_b = client.post(
        "/auth/register",
        json={
            "gym_name": "Gym B",
            "full_name": "Owner B",
            "email": "ownerb@gymb.com",
            "password": "PasswordB123!",
        },
    ).json()["access_token"]

    # Create staff in both gyms
    staff_a = client.post(
        "/staff/",
        headers=_auth_header(token_a),
        json={
            "full_name": "Manager A",
            "email": "managera@gyma.com",
            "password": "PasswordA123!",
            "role": "manager",
        },
    ).json()

    staff_b = client.post(
        "/staff/",
        headers=_auth_header(token_b),
        json={
            "full_name": "Manager B",
            "email": "managerb@gymb.com",
            "password": "PasswordB123!",
            "role": "manager",
        },
    ).json()

    # Create full resources in Gym A
    member_a = client.post(
        "/members/",
        headers=_auth_header(token_a),
        json={"full_name": "Member A", "phone": "1111111111"},
    ).json()
    plan_a = client.post(
        "/membership-plans/",
        headers=_auth_header(token_a),
        json={"name": "Plan A", "duration_days": 30, "price": "1000.00"},
    ).json()
    membership_a = client.post(
        "/member-memberships/",
        headers=_auth_header(token_a),
        json={
            "member_id": member_a["id"],
            "plan_id": plan_a["id"],
            "start_date": datetime.now(timezone.utc).isoformat(),
            "price": "1000.00",
        },
    ).json()
    payment_a = client.post(
        "/payments/",
        headers=_auth_header(token_a),
        json={
            "member_id": member_a["id"],
            "membership_id": membership_a["id"],
            "amount": "1000.00",
            "payment_method": "cash",
        },
    ).json()
    attendance_a = client.post(
        f"/attendance/check-in/{member_a['id']}",
        headers=_auth_header(token_a),
    ).json()
    expense_a = client.post(
        "/expenses/",
        headers=_auth_header(token_a),
        json={
            "title": "Gym A Expense",
            "category": "Rent",
            "amount": "500.00",
            "expense_date": datetime.now(timezone.utc).isoformat(),
        },
    ).json()
    notif_a = client.post(
        "/notifications/",
        headers=_auth_header(token_a),
        json={
            "title": "Gym A Notice",
            "message": "Internal A",
            "notification_type": "info",
        },
    ).json()

    # Create full resources in Gym B
    member_b = client.post(
        "/members/",
        headers=_auth_header(token_b),
        json={"full_name": "Member B", "phone": "2222222222"},
    ).json()
    plan_b = client.post(
        "/membership-plans/",
        headers=_auth_header(token_b),
        json={"name": "Plan B", "duration_days": 60, "price": "2000.00"},
    ).json()
    membership_b = client.post(
        "/member-memberships/",
        headers=_auth_header(token_b),
        json={
            "member_id": member_b["id"],
            "plan_id": plan_b["id"],
            "start_date": datetime.now(timezone.utc).isoformat(),
            "price": "2000.00",
        },
    ).json()
    payment_b = client.post(
        "/payments/",
        headers=_auth_header(token_b),
        json={
            "member_id": member_b["id"],
            "membership_id": membership_b["id"],
            "amount": "2000.00",
            "payment_method": "upi",
        },
    ).json()
    attendance_b = client.post(
        f"/attendance/check-in/{member_b['id']}",
        headers=_auth_header(token_b),
    ).json()
    expense_b = client.post(
        "/expenses/",
        headers=_auth_header(token_b),
        json={
            "title": "Gym B Expense",
            "category": "Rent",
            "amount": "800.00",
            "expense_date": datetime.now(timezone.utc).isoformat(),
        },
    ).json()
    notif_b = client.post(
        "/notifications/",
        headers=_auth_header(token_b),
        json={
            "title": "Gym B Notice",
            "message": "Internal B",
            "notification_type": "info",
        },
    ).json()

    gym_a = {
        "token": token_a,
        "owner_user_id": client.get("/auth/me", headers=_auth_header(token_a)).json()["id"],
        "gym_id": member_a["gym_id"],
        "staff": staff_a,
        "member": member_a,
        "plan": plan_a,
        "membership": membership_a,
        "payment": payment_a,
        "attendance": attendance_a,
        "expense": expense_a,
        "notification": notif_a,
    }
    gym_b = {
        "token": token_b,
        "owner_user_id": client.get("/auth/me", headers=_auth_header(token_b)).json()["id"],
        "gym_id": member_b["gym_id"],
        "staff": staff_b,
        "member": member_b,
        "plan": plan_b,
        "membership": membership_b,
        "payment": payment_b,
        "attendance": attendance_b,
        "expense": expense_b,
        "notification": notif_b,
    }
    return gym_a, gym_b


def _assert_bidirectional_isolation(client, actor, target):
    h = _auth_header(actor["token"])

    # List endpoints only contain actor's gym records
    assert all(m["gym_id"] == actor["gym_id"] for m in client.get("/members/", headers=h).json())
    assert all(p["gym_id"] == actor["gym_id"] for p in client.get("/membership-plans/", headers=h).json())
    assert all(mm["gym_id"] == actor["gym_id"] for mm in client.get("/member-memberships/", headers=h).json())
    assert all(p["gym_id"] == actor["gym_id"] for p in client.get("/payments/", headers=h).json())
    assert all(a["gym_id"] == actor["gym_id"] for a in client.get("/attendance/", headers=h).json())
    assert all(e["gym_id"] == actor["gym_id"] for e in client.get("/expenses/", headers=h).json())
    assert all(s["gym_id"] == actor["gym_id"] for s in client.get("/staff/", headers=h).json())
    assert all(n["gym_id"] == actor["gym_id"] for n in client.get("/notifications/", headers=h).json())
    assert all(al["gym_id"] == actor["gym_id"] for al in client.get("/audit-logs/", headers=h).json())

    # Direct ID reads/writes against target gym return 404
    assert client.get(f"/members/{target['member']['id']}", headers=h).status_code == 404
    assert client.patch(f"/members/{target['member']['id']}", headers=h, json={"full_name": "Hacked"}).status_code == 404
    assert client.delete(f"/members/{target['member']['id']}", headers=h).status_code == 404

    assert client.get(f"/membership-plans/{target['plan']['id']}", headers=h).status_code == 404
    assert client.patch(f"/membership-plans/{target['plan']['id']}", headers=h, json={"name": "Hacked"}).status_code == 404
    assert client.delete(f"/membership-plans/{target['plan']['id']}", headers=h).status_code == 404

    assert client.get(f"/member-memberships/{target['membership']['id']}", headers=h).status_code == 404
    assert client.patch(f"/member-memberships/{target['membership']['id']}", headers=h, json={"status": "cancelled"}).status_code == 404
    assert client.delete(f"/member-memberships/{target['membership']['id']}", headers=h).status_code == 404

    assert client.get(f"/payments/{target['payment']['id']}", headers=h).status_code == 404
    assert client.patch(f"/payments/{target['payment']['id']}", headers=h, json={"notes": "Hacked"}).status_code == 404
    assert client.post(f"/payments/{target['payment']['id']}/refund", headers=h).status_code == 404

    assert client.get(f"/attendance/{target['attendance']['id']}", headers=h).status_code == 404
    assert client.post(f"/attendance/check-in/{target['member']['id']}", headers=h).status_code == 404
    assert client.post(f"/attendance/check-out/{target['member']['id']}", headers=h).status_code == 404

    assert client.get(f"/expenses/{target['expense']['id']}", headers=h).status_code == 404
    assert client.patch(f"/expenses/{target['expense']['id']}", headers=h, json={"title": "Hacked"}).status_code == 404
    assert client.post(f"/expenses/{target['expense']['id']}/approve", headers=h).status_code == 404
    assert client.delete(f"/expenses/{target['expense']['id']}", headers=h).status_code == 404

    assert client.get(f"/staff/{target['staff']['id']}", headers=h).status_code == 404
    assert client.patch(f"/staff/{target['staff']['id']}", headers=h, json={"is_active": False}).status_code == 404

    assert client.patch(f"/notifications/{target['notification']['id']}/read", headers=h).status_code == 404

    # Cross-tenant relational creation attempts fail cleanly
    assert client.post(
        "/member-memberships/",
        headers=h,
        json={
            "member_id": target["member"]["id"],
            "plan_id": actor["plan"]["id"],
            "start_date": datetime.now(timezone.utc).isoformat(),
            "price": "500.00",
        },
    ).status_code == 404
    assert client.post(
        "/payments/",
        headers=h,
        json={
            "member_id": target["member"]["id"],
            "amount": "500.00",
            "payment_method": "cash",
        },
    ).status_code == 404
    assert client.post(
        "/notifications/",
        headers=h,
        json={
            "user_id": target["staff"]["user_id"],
            "title": "Cross tenant",
            "message": "Should fail",
            "notification_type": "info",
        },
    ).status_code == 404


def test_cross_tenant_isolation_bidirectional_via_api(client):
    gym_a, gym_b = _seed_two_gyms(client)
    _assert_bidirectional_isolation(client, gym_a, gym_b)
    _assert_bidirectional_isolation(client, gym_b, gym_a)


def _apply_signed_owner_context(db_session, gym):
    set_tenant_context(
        db_session,
        gym["gym_id"],
        gym["owner_user_id"],
        user_role="owner",
    )


def _assert_runtime_delete_privilege_denied(db_session, member_id):
    with pytest.raises(ProgrammingError) as exc_info:
        db_session.execute(
            text("DELETE FROM members WHERE id = :member_id"),
            {"member_id": member_id},
        )
    original = exc_info.value.orig
    assert getattr(original, "sqlstate", None) == "42501"
    assert "permission denied for table members" in str(original).lower()
    db_session.rollback()


def _assert_cross_gym_database_fence(db_session, actor, target):
    _apply_signed_owner_context(db_session, actor)
    assert db_session.execute(
        text("SELECT id FROM members WHERE id = :member_id"),
        {"member_id": target["member"]["id"]},
    ).first() is None
    assert db_session.execute(
        text("UPDATE members SET full_name = 'cross-gym-change' WHERE id = :member_id"),
        {"member_id": target["member"]["id"]},
    ).rowcount == 0
    _assert_runtime_delete_privilege_denied(
        db_session, target["member"]["id"]
    )
    _apply_signed_owner_context(db_session, actor)
    with pytest.raises(ProgrammingError):
        db_session.execute(
            text(
                "INSERT INTO members "
                "(id, gym_id, full_name, phone, is_active, joined_at) "
                "VALUES (gen_random_uuid(), :gym_id, 'Cross-gym insert', :phone, true, now())"
            ),
            {"gym_id": target["gym_id"], "phone": "991" + target["member"]["id"][-7:]},
        )
    db_session.rollback()


def test_postgres_rls_enforces_cross_gym_crud_in_both_directions(client, db_session):
    gym_a, gym_b = _seed_two_gyms(client)
    _assert_cross_gym_database_fence(db_session, gym_a, gym_b)
    _assert_cross_gym_database_fence(db_session, gym_b, gym_a)

    _apply_signed_owner_context(db_session, gym_a)
    visible_members = db_session.query(Member).all()
    assert all(str(member.gym_id) == gym_a["gym_id"] for member in visible_members)

    with pytest.raises(ProgrammingError):
        db_session.execute(
            text("SELECT hashed_password FROM users WHERE id = :user_id"),
            {"user_id": gym_a["owner_user_id"]},
        ).first()
    db_session.rollback()


def test_postgres_rls_rejects_tampered_signed_tenant_context(client, db_session):
    gym_a, gym_b = _seed_two_gyms(client)
    _apply_signed_owner_context(db_session, gym_a)
    db_session.execute(
        text(
            "SELECT set_config('app.current_gym_id', :gym_id, true), "
            "set_config('app.current_user_id', :user_id, true)"
        ),
        {"gym_id": gym_b["gym_id"], "user_id": gym_b["owner_user_id"]},
    )
    assert db_session.execute(
        text("SELECT id FROM members WHERE id = :member_id"),
        {"member_id": gym_b["member"]["id"]},
    ).first() is None
    assert db_session.execute(
        text("UPDATE members SET full_name = 'tampered' WHERE id = :member_id"),
        {"member_id": gym_b["member"]["id"]},
    ).rowcount == 0
    _assert_runtime_delete_privilege_denied(
        db_session, gym_b["member"]["id"]
    )
    db_session.rollback()

    # A caller holding only the runtime SQL credential can SET arbitrary GUC
    # text, but cannot produce a valid HMAC context and therefore sees no rows.
    db_session.execute(text("SET LOCAL ROLE gymos_app"))
    db_session.execute(
        text(
            "SELECT set_config('app.current_gym_id', :gym_id, true), "
            "set_config('app.current_user_id', :user_id, true), "
            "set_config('app.current_user_role', 'owner', true), "
            "set_config('app.creating_user_id', '', true)"
        ),
        {"gym_id": gym_b["gym_id"], "user_id": gym_b["owner_user_id"]},
    )
    assert db_session.execute(text("SELECT id FROM members")).all() == []
    db_session.rollback()


def test_runtime_sql_cannot_promote_staff_to_owner(client, db_session):
    gym_a, _ = _seed_two_gyms(client)
    _apply_signed_owner_context(db_session, gym_a)
    with pytest.raises(ProgrammingError):
        db_session.execute(
            text("UPDATE gym_users SET role = 'owner' WHERE id = :staff_id"),
            {"staff_id": gym_a["staff"]["id"]},
        )
    db_session.rollback()


def test_runtime_sql_staff_writes_require_owner_context(client, db_session):
    gym_a, _ = _seed_two_gyms(client)
    receptionist_response = client.post(
        "/staff/",
        headers=_auth_header(gym_a["token"]),
        json={
            "full_name": "Receptionist A",
            "email": "receptionista@gyma.com",
            "password": "PasswordA123!",
            "role": "receptionist",
        },
    )
    assert receptionist_response.status_code == 201
    receptionist = receptionist_response.json()

    # The database receives a signed role context from the trusted FastAPI
    # process. Manager and Receptionist contexts cannot change staff rows even
    # to another non-privileged role; the Owner API remains the authorized path.
    for actor in (gym_a["staff"], receptionist):
        set_tenant_context(
            db_session,
            gym_a["gym_id"],
            user_id=actor["user_id"],
            user_role=actor["role"],
        )
        result = db_session.execute(
            text("UPDATE gym_users SET role = 'receptionist' WHERE id = :staff_id"),
            {"staff_id": actor["id"]},
        )
        assert result.rowcount == 0
        db_session.rollback()
