from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from jose import jwt

from app.api.routes import members as members_route
from app.api.routes import staff as staff_route
from app.api.routes import trainer_onboarding
from app.core.config import settings
from app.core.permissions import GymRole, Permission, ROLE_PERMISSIONS, require_any_permissions
from app.db.context_signing import (
    sign_trainer_otp_rollback,
    sign_trainer_otp_send,
    sign_trainer_otp_verify,
)
from app.db.database import (
    assert_platform_trainer_onboarding_binding,
    set_platform_trainer_onboarding_context,
)
from app.schemas.member import MemberUpdate
from app.schemas.trainer_onboarding import TrainerInvitationCreate, TrainerOTPVerify
from app.services.otp_delivery import OTPDeliveryError


def test_trainer_permissions_are_strictly_least_privilege():
    trainer_perms = ROLE_PERMISSIONS[GymRole.TRAINER.value]
    assert trainer_perms == {
        Permission.MEMBERS_READ,
        Permission.MEMBERSHIPS_READ,
        Permission.ATTENDANCE_READ,
    }
    assert Permission.PAYMENTS_READ not in trainer_perms
    assert Permission.FINANCIAL_REPORTS_UNRESTRICTED not in trainer_perms
    assert Permission.EXPENSES_READ not in trainer_perms
    assert Permission.MEMBERS_WRITE not in trainer_perms
    assert Permission.ATTENDANCE_MANAGE not in trainer_perms
    assert Permission.STAFF_READ not in trainer_perms


def test_require_any_permissions_allows_trainer_attendance_read():
    checker = require_any_permissions(
        Permission.ATTENDANCE_READ, Permission.ATTENDANCE_MANAGE
    )
    trainer = {"role": GymRole.TRAINER.value}
    assert checker(current_user=trainer) == trainer
    with pytest.raises(HTTPException) as exc:
        checker(current_user={"role": "unknown"})
    assert exc.value.status_code == 403


def test_trainer_onboarding_signing_and_platform_context_binding():
    class FakeConn:
        def execute(self, _stmt):
            return SimpleNamespace(one=lambda: (4242, "987654"))

    class FakePlatformDB:
        _gymos_identity = "PLATFORM"

        def __init__(self):
            self.info = {}

        def in_transaction(self):
            return False

        def connection(self):
            return FakeConn()

    db = FakePlatformDB()
    gym_id = uuid4()
    token_hash = "a" * 64
    pid, xid = set_platform_trainer_onboarding_context(
        db, gym_id=gym_id, token_hash=token_hash
    )
    assert (pid, xid) == (4242, "987654")

    # Simulate after_begin transaction pin as database.py does
    db.info["_gymos_transaction_context"] = (
        "PLATFORM",
        "trainer_onboarding",
        str(gym_id),
        token_hash,
    )
    assert_platform_trainer_onboarding_binding(db, gym_id=gym_id, token_hash=token_hash)

    with pytest.raises(RuntimeError, match="differs from its transaction binding"):
        assert_platform_trainer_onboarding_binding(
            db, gym_id=uuid4(), token_hash=token_hash
        )

    n1, s1 = sign_trainer_otp_send(
        gym_id, token_hash, "b" * 64, backend_pid=pid, transaction_id=xid
    )
    n2, s2 = sign_trainer_otp_rollback(
        gym_id, token_hash, "b" * 64, backend_pid=pid, transaction_id=xid
    )
    n3, s3 = sign_trainer_otp_verify(
        gym_id, token_hash, "b" * 64, uuid4(), backend_pid=pid, transaction_id=xid
    )
    assert len(s1) == 64 and len(s2) == 64 and len(s3) == 64
    assert len(n1) >= 16 and len(n2) >= 16 and len(n3) >= 16


def test_public_send_otp_persists_before_delivery_and_rolls_back_on_error(monkeypatch):
    events = []
    gym_id = uuid4()
    inv_id = uuid4()

    class FakeResult:
        def __init__(self, row):
            self._row = row

        def mappings(self):
            return SimpleNamespace(one_or_none=lambda: self._row)

    class FakeDB:
        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "prepare_trainer_otp_send" in sql:
                events.append(("prepare", params["otp_hash"]))
                return FakeResult(
                    {
                        "outcome": "ok",
                        "invitation_id": inv_id,
                        "email": "trainer@example.com",
                        "phone": "+919999999999",
                        "prev_otp_hash": None,
                        "prev_otp_expires_at": None,
                        "prev_otp_sent_at": None,
                        "prev_otp_attempts": 0,
                    }
                )
            if "rollback_trainer_otp_send" in sql:
                events.append(("rollback", params["expected_otp_hash"]))
                return FakeResult(None)
            raise AssertionError(f"Unexpected SQL: {sql}")

        def commit(self):
            events.append(("commit", None))

        def rollback(self):
            events.append(("db_rollback", None))

    monkeypatch.setattr(
        trainer_onboarding,
        "set_platform_trainer_onboarding_context",
        lambda db, gym_id, token_hash: (101, "555"),
    )
    monkeypatch.setattr(
        trainer_onboarding,
        "assert_platform_trainer_onboarding_binding",
        lambda db, gym_id, token_hash: None,
    )

    def fail_send(_dest, _code):
        events.append(("send_otp", None))
        raise OTPDeliveryError("SMTP unavailable")

    monkeypatch.setattr(trainer_onboarding, "send_otp", fail_send)

    with pytest.raises(HTTPException) as exc:
        trainer_onboarding.request_trainer_otp(gym_id=gym_id, token="secret-token", db=FakeDB())

    assert exc.value.status_code == 503
    # Prepare + commit MUST happen BEFORE send_otp, and rollback_trainer_otp_send AFTER failure.
    assert [e[0] for e in events] == ["prepare", "commit", "send_otp", "rollback", "commit"]


def test_public_verify_returns_trainer_jwt_and_never_uses_owner_tenant_context(monkeypatch):
    gym_id = uuid4()
    activated_user_id = uuid4()

    class FakeResult:
        def __init__(self, row):
            self._row = row

        def mappings(self):
            return SimpleNamespace(one_or_none=lambda: self._row)

    class FakeDB:
        def __init__(self):
            self.committed = False

        def execute(self, stmt, params=None):
            assert "verify_trainer_otp_and_activate" in str(stmt)
            return FakeResult({"outcome": "activated", "activated_user_id": activated_user_id})

        def commit(self):
            self.committed = True

        def rollback(self):
            raise AssertionError("Should not rollback on activation")

    assert not hasattr(trainer_onboarding, "set_tenant_context")
    monkeypatch.setattr(
        trainer_onboarding,
        "set_platform_trainer_onboarding_context",
        lambda db, gym_id, token_hash: (102, "777"),
    )
    monkeypatch.setattr(
        trainer_onboarding,
        "assert_platform_trainer_onboarding_binding",
        lambda db, gym_id, token_hash: None,
    )

    db = FakeDB()
    resp = trainer_onboarding.verify_trainer_otp(
        gym_id=gym_id,
        token="secret-token",
        data=TrainerOTPVerify(otp="123456"),
        db=db,
    )
    assert db.committed is True
    assert resp.role == "trainer"
    claims = jwt.decode(resp.access_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    assert claims["sub"] == str(activated_user_id)
    assert claims["gym_id"] == str(gym_id)
    assert claims["role"] == "trainer"
    assert claims["auth_scope"] == "gym"


def test_public_verify_maps_security_and_conflict_outcomes(monkeypatch):
    gym_id = uuid4()
    monkeypatch.setattr(
        trainer_onboarding,
        "set_platform_trainer_onboarding_context",
        lambda db, gym_id, token_hash: (102, "777"),
    )
    monkeypatch.setattr(
        trainer_onboarding,
        "assert_platform_trainer_onboarding_binding",
        lambda db, gym_id, token_hash: None,
    )

    for outcome, expected_status, expect_commit in (
        ("invalid_otp", 400, True),
        ("otp_expired", 400, False),
        ("too_many_attempts", 429, False),
        ("invalid_invitation", 404, False),
        ("email_conflict", 409, False),
        ("gym_inactive", 403, False),
    ):
        state = {"committed": False, "rolled_back": False}

        class FakeDB:
            def execute(self, _stmt, _params=None):
                return SimpleNamespace(
                    mappings=lambda: SimpleNamespace(
                        one_or_none=lambda: {"outcome": outcome, "activated_user_id": None}
                    )
                )

            def commit(self):
                state["committed"] = True

            def rollback(self):
                state["rolled_back"] = True

        with pytest.raises(HTTPException) as exc:
            trainer_onboarding.verify_trainer_otp(
                gym_id=gym_id,
                token="secret-token",
                data=TrainerOTPVerify(otp="123456"),
                db=FakeDB(),
            )
        assert exc.value.status_code == expected_status
        assert state["committed"] is expect_commit
        assert state["rolled_back"] is (not expect_commit)


def test_revoke_invitation_clears_otp_data_and_writes_audit_log():
    gym_id = uuid4()
    owner_id = uuid4()
    inv = SimpleNamespace(
        id=uuid4(),
        gym_id=gym_id,
        email="trainer@example.com",
        revoked_at=None,
        otp_hash="deadbeef" * 8,
        otp_expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )

    class FakeDB:
        def __init__(self):
            self.added = []
            self.committed = False

        def scalar(self, _stmt):
            return inv

        def add(self, obj):
            self.added.append(obj)

        def commit(self):
            self.committed = True

    db = FakeDB()
    trainer_onboarding.revoke_trainer_invitation(
        invitation_id=inv.id,
        db=db,
        gym_id=gym_id,
        current_user={"user": SimpleNamespace(id=owner_id)},
    )
    assert inv.revoked_at is not None
    assert inv.otp_hash is None
    assert inv.otp_expires_at is None
    assert db.committed is True
    assert any(getattr(item, "action", None) == "TRAINER_INVITATION_REVOKED" for item in db.added)


def test_trainer_assignment_requires_owner_and_valid_active_trainer():
    gym_id = uuid4()
    trainer_user_id = uuid4()

    with pytest.raises(HTTPException) as exc:
        members_route._validate_trainer_assignment(
            db=None,
            gym_id=gym_id,
            trainer_user_id=trainer_user_id,
            current_user={"role": "manager"},
        )
    assert exc.value.status_code == 403

    class FakeQuery:
        def __init__(self, result):
            self._result = result

        def filter(self, *_args):
            return self

        def with_for_update(self):
            return self

        def first(self):
            return self._result

    class FakeDB:
        def __init__(self, result):
            self._result = result

        def query(self, _model):
            return FakeQuery(self._result)

    # Reject non-trainer role
    with pytest.raises(HTTPException) as exc_role:
        members_route._validate_trainer_assignment(
            db=FakeDB(SimpleNamespace(role="receptionist", is_active=True)),
            gym_id=gym_id,
            trainer_user_id=trainer_user_id,
            current_user={"role": "owner"},
        )
    assert exc_role.value.status_code == 400

    # Reject inactive trainer
    with pytest.raises(HTTPException) as exc_inactive:
        members_route._validate_trainer_assignment(
            db=FakeDB(SimpleNamespace(role="trainer", is_active=False)),
            gym_id=gym_id,
            trainer_user_id=trainer_user_id,
            current_user={"role": "owner"},
        )
    assert exc_inactive.value.status_code == 400

    # Accept active trainer
    members_route._validate_trainer_assignment(
        db=FakeDB(SimpleNamespace(role="trainer", is_active=True)),
        gym_id=gym_id,
        trainer_user_id=trainer_user_id,
        current_user={"role": "owner"},
    )
