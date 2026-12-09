from datetime import datetime, timezone
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.models import Member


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


def test_postgres_rls_enforced_at_database_layer(client, db_session):
    gym_a, gym_b = _seed_two_gyms(client)

    # Query members WITHOUT an ORM WHERE filter under gymos_app + Gym A context
    db_session.execute(text("SET LOCAL ROLE gymos_app"))
    db_session.execute(
        text("SELECT set_config('app.current_gym_id', :gid, true)"),
        {"gid": gym_a["gym_id"]},
    )
    visible_members = db_session.query(Member).all()
    assert len(visible_members) == 1
    assert str(visible_members[0].gym_id) == gym_a["gym_id"]

    # Attempting to insert a member with Gym B's gym_id while context is Gym A fails RLS WITH CHECK
    with pytest.raises(ProgrammingError):
        db_session.execute(
            text(
                "INSERT INTO members (id, gym_id, full_name, phone, is_active, joined_at) "
                "VALUES (gen_random_uuid(), :bad_gid, 'Bypass Attempt', '9999999999', true, now())"
            ),
            {"bad_gid": gym_b["gym_id"]},
        )
    db_session.rollback()

    # alembic_version is completely inaccessible to gymos_app
    db_session.execute(text("SET LOCAL ROLE gymos_app"))
    with pytest.raises(ProgrammingError):
        db_session.execute(text("SELECT version_num FROM alembic_version")).fetchall()
    db_session.rollback()

    # gymos_app cannot DELETE from audit_logs, expenses, or payments
    db_session.execute(text("SET LOCAL ROLE gymos_app"))
    db_session.execute(
        text("SELECT set_config('app.current_gym_id', :gid, true)"),
        {"gid": gym_a["gym_id"]},
    )
    for table_name in ("audit_logs", "expenses", "payments"):
        with pytest.raises(ProgrammingError):
            db_session.execute(text(f"DELETE FROM {table_name}"))
        db_session.rollback()
        db_session.execute(text("SET LOCAL ROLE gymos_app"))
        db_session.execute(
            text("SELECT set_config('app.current_gym_id', :gid, true)"),
            {"gid": gym_a["gym_id"]},
        )
