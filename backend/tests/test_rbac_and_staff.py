from datetime import datetime, timezone
from uuid import UUID

import pytest
from sqlalchemy import select

from app.core.security import create_access_token, hash_password
from app.models import AuditLog, Gym, GymUser, Member, Payment, User


pytestmark = pytest.mark.db


def _register_gym(client, *, gym_name: str, full_name: str, email: str, password: str = "OwnerPass123!"):
    res = client.post(
        "/auth/register",
        json={
            "gym_name": gym_name,
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def _login(client, email: str, password: str):
    return client.post(
        "/auth/login",
        data={"username": email, "password": password},
    )


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_owner_can_create_multiple_managers_and_receptionists_and_manage_staff(client, db_session):
    owner_token = _register_gym(
        client,
        gym_name="Alpha Gym",
        full_name="Alpha Owner",
        email="owner@alpha-gym.com",
    )

    me_res = client.get("/auth/me", headers=_auth_header(owner_token))
    assert me_res.status_code == 200
    assert me_res.json()["role"] == "owner"
    assert me_res.json()["is_super_admin"] is False

    # Create 2 managers and 2 receptionists
    created_ids = []
    for idx in (1, 2):
        res_mgr = client.post(
            "/staff/",
            headers=_auth_header(owner_token),
            json={
                "full_name": f"Manager {idx}",
                "email": f"mgr{idx}@alpha-gym.com",
                "password": "ManagerPass123!",
                "role": "manager",
            },
        )
        assert res_mgr.status_code == 201, res_mgr.text
        assert res_mgr.json()["role"] == "manager"
        assert res_mgr.json()["is_active"] is True
        created_ids.append(res_mgr.json()["id"])

        res_rec = client.post(
            "/staff/",
            headers=_auth_header(owner_token),
            json={
                "full_name": f"Receptionist {idx}",
                "email": f"rec{idx}@alpha-gym.com",
                "password": "ReceptionPass123!",
                "role": "receptionist",
            },
        )
        assert res_rec.status_code == 201, res_rec.text
        assert res_rec.json()["role"] == "receptionist"
        created_ids.append(res_rec.json()["id"])

    # Owner lists staff (owner + 4 staff = 5)
    list_res = client.get("/staff/", headers=_auth_header(owner_token))
    assert list_res.status_code == 200
    assert len(list_res.json()) == 5

    # Manager and receptionist can login and access /auth/me
    mgr_login = _login(client, "mgr1@alpha-gym.com", "ManagerPass123!")
    assert mgr_login.status_code == 200
    mgr_token = mgr_login.json()["access_token"]
    mgr_me = client.get("/auth/me", headers=_auth_header(mgr_token))
    assert mgr_me.status_code == 200
    assert mgr_me.json()["role"] == "manager"

    rec_login = _login(client, "rec1@alpha-gym.com", "ReceptionPass123!")
    assert rec_login.status_code == 200
    rec_token = rec_login.json()["access_token"]
    rec_me = client.get("/auth/me", headers=_auth_header(rec_token))
    assert rec_me.status_code == 200
    assert rec_me.json()["role"] == "receptionist"

    # Manager and receptionist cannot manage staff
    for staff_token in (mgr_token, rec_token):
        assert client.get("/staff/", headers=_auth_header(staff_token)).status_code == 403
        assert client.post(
            "/staff/",
            headers=_auth_header(staff_token),
            json={
                "full_name": "Unauthorized Staff",
                "email": "unauth@alpha-gym.com",
                "password": "Password123!",
                "role": "receptionist",
            },
        ).status_code == 403
        assert client.patch(
            f"/staff/{created_ids[0]}",
            headers=_auth_header(staff_token),
            json={"role": "receptionist"},
        ).status_code == 403

    # Owner cannot assign super_admin or owner via /staff/
    for bad_role in ("super_admin", "owner", "gym_owner"):
        esc_res = client.post(
            "/staff/",
            headers=_auth_header(owner_token),
            json={
                "full_name": "Escalation Attempt",
                "email": f"esc_{bad_role}@alpha-gym.com",
                "password": "Password123!",
                "role": bad_role,
            },
        )
        assert esc_res.status_code == 403

    # Owner promotes receptionist -> manager and deactivates manager 2
    rec_staff_id = created_ids[1]
    promote_res = client.patch(
        f"/staff/{rec_staff_id}",
        headers=_auth_header(owner_token),
        json={"role": "manager"},
    )
    assert promote_res.status_code == 200
    assert promote_res.json()["role"] == "manager"

    mgr2_staff_id = created_ids[2]
    deact_res = client.patch(
        f"/staff/{mgr2_staff_id}",
        headers=_auth_header(owner_token),
        json={"is_active": False},
    )
    assert deact_res.status_code == 200
    assert deact_res.json()["is_active"] is False

    # Inactive staff cannot log in or use existing token
    assert _login(client, "mgr2@alpha-gym.com", "ManagerPass123!").status_code == 403
    mgr2_user = db_session.scalar(select(User).where(User.email == "mgr2@alpha-gym.com"))
    mgr2_gu = db_session.scalar(select(GymUser).where(GymUser.user_id == mgr2_user.id))
    stale_token = create_access_token(
        {
            "sub": str(mgr2_user.id),
            "gym_id": str(mgr2_gu.gym_id),
            "auth_scope": "gym",
            "role": "manager",
        }
    )
    assert client.get("/members/", headers=_auth_header(stale_token)).status_code == 403

    # Audit logs must not contain any passwords or secrets
    logs = db_session.scalars(select(AuditLog)).all()
    assert len(logs) >= 4
    for log in logs:
        serialized = f"{log.description or ''} {log.changes or ''}"
        assert "ManagerPass123!" not in serialized
        assert "ReceptionPass123!" not in serialized
        assert "hashed_password" not in serialized


def test_super_admin_platform_controls_and_isolation_from_gym_roles(client, db_session):
    owner_token = _register_gym(
        client,
        gym_name="Beta Gym",
        full_name="Beta Owner",
        email="owner@beta-gym.com",
    )

    # Create a Super Admin directly in DB (never assignable via API)
    sa_user = User(
        full_name="Platform Super Admin",
        email="superadmin@gymos-admin.com",
        hashed_password=hash_password("SuperAdminPass123!"),
        is_active=True,
        is_super_admin=True,
    )
    db_session.add(sa_user)
    db_session.commit()
    db_session.refresh(sa_user)

    sa_login = _login(client, "superadmin@gymos-admin.com", "SuperAdminPass123!")
    assert sa_login.status_code == 200
    sa_token = sa_login.json()["access_token"]

    sa_me = client.get("/auth/me", headers=_auth_header(sa_token))
    assert sa_me.status_code == 200
    assert sa_me.json()["role"] == "super_admin"
    assert sa_me.json()["auth_scope"] == "platform"
    assert sa_me.json()["is_super_admin"] is True
    assert sa_me.json()["gym_id"] is None

    # Super Admin can list and deactivate/reactivate gyms
    gyms_res = client.get("/admin/gyms", headers=_auth_header(sa_token))
    assert gyms_res.status_code == 200
    assert len(gyms_res.json()) == 1
    gym_id = gyms_res.json()[0]["id"]

    # Gym Owner cannot access /admin/gyms
    assert client.get("/admin/gyms", headers=_auth_header(owner_token)).status_code == 403
    assert client.get("/members/", headers=_auth_header(owner_token)).status_code == 200

    # Missing and invalid credentials are rejected by all platform routes.
    assert client.get("/admin/gyms").status_code == 401
    assert client.get(
        "/admin/gyms",
        headers=_auth_header("not-a-valid-token"),
    ).status_code == 401

    # Managers and Receptionists remain gym-scoped and retain gym operations.
    manager_created = client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": "Beta Manager",
            "email": "manager@beta-gym.com",
            "password": "StaffPass123!",
            "role": "manager",
        },
    )
    assert manager_created.status_code == 201, manager_created.text
    receptionist_created = client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": "Beta Receptionist",
            "email": "receptionist@beta-gym.com",
            "password": "StaffPass123!",
            "role": "receptionist",
        },
    )
    assert receptionist_created.status_code == 201, receptionist_created.text

    manager_token = _login(
        client,
        "manager@beta-gym.com",
        "StaffPass123!",
    ).json()["access_token"]
    receptionist_token = _login(
        client,
        "receptionist@beta-gym.com",
        "StaffPass123!",
    ).json()["access_token"]
    for staff_token in (manager_token, receptionist_token):
        assert client.get("/admin/gyms", headers=_auth_header(staff_token)).status_code == 403
        assert client.get("/members/", headers=_auth_header(staff_token)).status_code == 200

    # Forged tokens claiming super_admin for non-super-admin user are rejected
    owner_user = db_session.scalar(select(User).where(User.email == "owner@beta-gym.com"))
    forged_sa_no_gym = create_access_token(
        {
            "sub": str(owner_user.id),
            "auth_scope": "platform",
            "role": "super_admin",
            "is_super_admin": True,
        }
    )
    assert client.get("/admin/gyms", headers=_auth_header(forged_sa_no_gym)).status_code == 401

    forged_sa_with_gym = create_access_token(
        {
            "sub": str(owner_user.id),
            "gym_id": gym_id,
            "auth_scope": "gym",
            "role": "super_admin",
            "is_super_admin": True,
        }
    )
    assert client.get("/admin/gyms", headers=_auth_header(forged_sa_with_gym)).status_code == 403

    # Deactivate gym -> owner is blocked from login and API access
    deact = client.patch(
        f"/admin/gyms/{gym_id}/status",
        headers=_auth_header(sa_token),
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert _login(client, "owner@beta-gym.com", "OwnerPass123!").status_code == 403
    assert client.get("/members/", headers=_auth_header(owner_token)).status_code == 403

    # Super Admin without gym_id context cannot hit gym-scoped operational endpoints
    assert client.get("/members/", headers=_auth_header(sa_token)).status_code == 403


def test_super_admin_with_gym_membership_is_limited_to_gym_scope(client, db_session):
    owner_token = _register_gym(
        client,
        gym_name="Scoped Gym",
        full_name="Scoped Owner",
        email="owner@scoped-gym.com",
    )
    gym_id = client.get("/auth/me", headers=_auth_header(owner_token)).json()["gym_id"]

    super_admin = User(
        full_name="Scoped Platform Admin",
        email="superadmin@scoped-gym.com",
        hashed_password=hash_password("PlatformPass123!"),
        is_active=True,
        is_super_admin=True,
    )
    db_session.add(super_admin)
    db_session.flush()
    db_session.add(
        GymUser(
            gym_id=UUID(gym_id),
            user_id=super_admin.id,
            role="manager",
            is_active=True,
        )
    )
    db_session.commit()

    login = _login(client, "superadmin@scoped-gym.com", "PlatformPass123!")
    assert login.status_code == 200, login.text
    gym_token = login.json()["access_token"]

    me = client.get("/auth/me", headers=_auth_header(gym_token))
    assert me.status_code == 200
    assert me.json()["auth_scope"] == "gym"
    assert me.json()["gym_id"] == gym_id
    assert me.json()["role"] == "manager"
    assert me.json()["is_super_admin"] is False

    assert client.get("/admin/gyms", headers=_auth_header(gym_token)).status_code == 403
    assert client.get("/members/", headers=_auth_header(gym_token)).status_code == 200


def test_expense_and_financial_report_rbac_with_audit_diffs(client, db_session):
    owner_token = _register_gym(
        client,
        gym_name="Expense Gym",
        full_name="Expense Owner",
        email="owner@expense-gym.com",
    )
    client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": "Gym Manager",
            "email": "manager@expense-gym.com",
            "password": "ManagerPass123!",
            "role": "manager",
        },
    )
    client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": "Gym Receptionist",
            "email": "reception@expense-gym.com",
            "password": "ReceptionPass123!",
            "role": "receptionist",
        },
    )

    mgr_token = _login(client, "manager@expense-gym.com", "ManagerPass123!").json()["access_token"]
    rec_token = _login(client, "reception@expense-gym.com", "ReceptionPass123!").json()["access_token"]

    # Receptionist has zero access to expenses or reports
    assert client.get("/expenses/", headers=_auth_header(rec_token)).status_code == 403
    assert client.post(
        "/expenses/",
        headers=_auth_header(rec_token),
        json={
            "title": "Towels",
            "category": "Supplies",
            "amount": "50.00",
            "expense_date": datetime.now(timezone.utc).isoformat(),
        },
    ).status_code == 403
    assert client.get("/reports/financial", headers=_auth_header(rec_token)).status_code == 403

    # Manager creates expense (pending)
    exp_res = client.post(
        "/expenses/",
        headers=_auth_header(mgr_token),
        json={
            "title": "Dumbbell Rack",
            "category": "Equipment",
            "amount": "250.00",
            "description": "Free weights rack",
            "expense_date": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert exp_res.status_code == 201, exp_res.text
    expense_id = exp_res.json()["id"]
    assert exp_res.json()["status"] == "pending"

    # Manager can view & edit pending expense, with JSONB diff audit log
    assert client.get(f"/expenses/{expense_id}", headers=_auth_header(mgr_token)).status_code == 200
    patch_res = client.patch(
        f"/expenses/{expense_id}",
        headers=_auth_header(mgr_token),
        json={"title": "Heavy Dumbbell Rack", "amount": "275.00"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "Heavy Dumbbell Rack"

    update_log = db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == expense_id,
            AuditLog.action == "EXPENSE_UPDATED",
        )
    )
    assert update_log is not None
    assert update_log.changes["title"] == {"old": "Dumbbell Rack", "new": "Heavy Dumbbell Rack"}
    assert update_log.changes["amount"] == {"old": "250.00", "new": "275.00"}

    # Manager CANNOT approve, reject, delete expenses, or access financial reports or audit logs
    assert client.post(f"/expenses/{expense_id}/approve", headers=_auth_header(mgr_token)).status_code == 403
    assert client.post(f"/expenses/{expense_id}/reject", headers=_auth_header(mgr_token)).status_code == 403
    assert client.delete(f"/expenses/{expense_id}", headers=_auth_header(mgr_token)).status_code == 403
    assert client.get("/reports/financial", headers=_auth_header(mgr_token)).status_code == 403
    assert client.get("/audit-logs/", headers=_auth_header(mgr_token)).status_code == 403

    # Owner CAN approve, read financial reports, read audit logs, and soft-delete expenses
    approve_res = client.post(f"/expenses/{expense_id}/approve", headers=_auth_header(owner_token))
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    # Manager cannot edit an approved expense
    assert client.patch(
        f"/expenses/{expense_id}",
        headers=_auth_header(mgr_token),
        json={"title": "Tampered"},
    ).status_code == 403

    report_res = client.get("/reports/financial", headers=_auth_header(owner_token))
    assert report_res.status_code == 200
    assert report_res.json()["total_approved_expenses"] == "275.00"

    audit_res = client.get("/audit-logs/", headers=_auth_header(owner_token))
    assert audit_res.status_code == 200
    assert any(item["action"] == "EXPENSE_APPROVED" for item in audit_res.json())

    del_res = client.delete(f"/expenses/{expense_id}", headers=_auth_header(owner_token))
    assert del_res.status_code == 200
    assert client.get(f"/expenses/{expense_id}", headers=_auth_header(owner_token)).status_code == 404


def test_payment_and_operational_rbac(client, db_session):
    owner_token = _register_gym(
        client,
        gym_name="Payment Gym",
        full_name="Payment Owner",
        email="owner@payment-gym.com",
    )
    client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": "Pay Manager",
            "email": "manager@payment-gym.com",
            "password": "ManagerPass123!",
            "role": "manager",
        },
    )
    client.post(
        "/staff/",
        headers=_auth_header(owner_token),
        json={
            "full_name": "Pay Receptionist",
            "email": "reception@payment-gym.com",
            "password": "ReceptionPass123!",
            "role": "receptionist",
        },
    )

    mgr_token = _login(client, "manager@payment-gym.com", "ManagerPass123!").json()["access_token"]
    rec_token = _login(client, "reception@payment-gym.com", "ReceptionPass123!").json()["access_token"]

    # Receptionist creates member and completed payment
    member_res = client.post(
        "/members/",
        headers=_auth_header(rec_token),
        json={"full_name": "John Doe", "phone": "9876543210"},
    )
    assert member_res.status_code == 201
    member_id = member_res.json()["id"]
    gym_id = member_res.json()["gym_id"]

    completed_pay = client.post(
        "/payments/",
        headers=_auth_header(rec_token),
        json={"member_id": member_id, "amount": "1500.00", "payment_method": "upi"},
    )
    assert completed_pay.status_code == 201
    completed_pay_id = completed_pay.json()["id"]

    # Insert a pending payment directly to test pending-payment rules
    pending_pay = Payment(
        gym_id=UUID(gym_id),
        member_id=UUID(member_id),
        amount=500,
        payment_method="cash",
        status="pending",
    )
    db_session.add(pending_pay)
    db_session.commit()
    db_session.refresh(pending_pay)

    # Receptionist cannot patch or refund payments, nor deactivate members
    assert client.patch(
        f"/payments/{pending_pay.id}",
        headers=_auth_header(rec_token),
        json={"notes": "Front desk note"},
    ).status_code == 403
    assert client.post(
        f"/payments/{completed_pay_id}/refund",
        headers=_auth_header(rec_token),
    ).status_code == 403
    assert client.delete(
        f"/members/{member_id}",
        headers=_auth_header(rec_token),
    ).status_code == 403

    # Manager CAN patch operational fields on a pending payment (logged in audit_logs)
    mgr_patch = client.patch(
        f"/payments/{pending_pay.id}",
        headers=_auth_header(mgr_token),
        json={"payment_method": "upi", "transaction_reference": "UTR123", "notes": "Verified ref"},
    )
    assert mgr_patch.status_code == 200
    assert mgr_patch.json()["transaction_reference"] == "UTR123"

    # Manager CANNOT modify amount or status on pending payment, nor patch completed payment, nor refund
    assert client.patch(
        f"/payments/{pending_pay.id}",
        headers=_auth_header(mgr_token),
        json={"amount": "100.00"},
    ).status_code == 403
    assert client.patch(
        f"/payments/{pending_pay.id}",
        headers=_auth_header(mgr_token),
        json={"status": "completed"},
    ).status_code == 403
    assert client.patch(
        f"/payments/{completed_pay_id}",
        headers=_auth_header(mgr_token),
        json={"notes": "Touch completed"},
    ).status_code == 403
    assert client.post(
        f"/payments/{completed_pay_id}/refund",
        headers=_auth_header(mgr_token),
    ).status_code == 403

    # Owner CAN issue refund on completed payment and audit log records it
    refund_res = client.post(
        f"/payments/{completed_pay_id}/refund",
        headers=_auth_header(owner_token),
    )
    assert refund_res.status_code == 200
    assert refund_res.json()["status"] == "refunded"

    refund_log = db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == completed_pay_id,
            AuditLog.action == "PAYMENT_REFUNDED",
        )
    )
    assert refund_log is not None
    assert refund_log.changes == {"status": {"old": "completed", "new": "refunded"}}
