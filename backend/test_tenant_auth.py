"""In-memory regression tests for gym-scoped authentication claims."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException


class _FakeQuery:
    def __init__(self, membership, operations):
        self.membership = membership
        self.operations = operations

    def filter(self, *criteria):
        for criterion in criteria:
            column_name = criterion.left.key
            expected_value = criterion.right.value
            if getattr(self.membership, column_name) != expected_value:
                self.membership = None
                break
        return self

    def first(self):
        self.operations.append("GYM_USER SELECT")
        return self.membership


class _FakeDatabase:
    def __init__(self, user, gym, membership):
        self.user = user
        self.gym = gym
        self.membership = membership
        self.operations = []

    def scalar(self, _statement):
        self.operations.append("USER SELECT")
        return self.user

    def get(self, _model, record_id):
        self.operations.append("GYM SELECT")
        if record_id == self.gym.id:
            return self.gym
        return None

    def query(self, _model):
        return _FakeQuery(self.membership, self.operations)

    def commit(self):
        self.operations.append("COMMIT")


def _auth_context():
    from app.core import dependencies
    from app.core.security import create_access_token

    user_id = uuid4()
    gym_id = uuid4()
    user = SimpleNamespace(
        id=user_id,
        full_name="In-memory Owner",
        email="owner@example.invalid",
        is_active=True,
        is_super_admin=False,
        created_at=None,
    )
    gym = SimpleNamespace(id=gym_id, is_active=True)
    membership = SimpleNamespace(
        user_id=user_id,
        gym_id=gym_id,
        role="owner",
        is_active=True,
    )
    database = _FakeDatabase(user, gym, membership)
    return dependencies, create_access_token, database, user, gym


def test_valid_gym_membership_uses_database_role_not_token_role(monkeypatch):
    (
        dependencies,
        create_access_token,
        database,
        user,
        gym,
    ) = _auth_context()
    tenant_context = []

    def capture_tenant_context(db, gym_id, user_id=None, **kwargs):
        tenant_context.append(
            {
                "gym_id": gym_id,
                "user_id": user_id,
                "user_role": kwargs.get("user_role"),
                "operations": tuple(db.operations),
            }
        )

    monkeypatch.setattr(
        dependencies,
        "set_tenant_context",
        capture_tenant_context,
    )
    token = create_access_token(
        {
            "sub": str(user.id),
            "gym_id": str(gym.id),
            "auth_scope": "gym",
            "role": "invalid_role",
        }
    )

    result = dependencies.get_current_user(token=token, db=database)

    assert result["gym_id"] == gym.id
    assert result["role"] == "owner"
    assert result["auth_scope"] == "gym"
    assert tenant_context == [
        {
            "gym_id": gym.id,
            "user_id": user.id,
            "user_role": None,
            "operations": (),
        },
        {
            "gym_id": gym.id,
            "user_id": user.id,
            "user_role": "owner",
            "operations": (
                "USER SELECT",
                "GYM_USER SELECT",
                "GYM SELECT",
                "COMMIT",
            ),
        },
    ]


def test_token_for_unassigned_gym_is_rejected(monkeypatch):
    (
        dependencies,
        create_access_token,
        database,
        user,
        _unused_gym,
    ) = _auth_context()
    tenant_context = []
    monkeypatch.setattr(
        dependencies,
        "set_tenant_context",
        lambda *args, **kwargs: tenant_context.append((args, kwargs)),
    )
    token = create_access_token(
        {
            "sub": str(user.id),
            "gym_id": str(uuid4()),
            "auth_scope": "gym",
            "role": "owner",
        }
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_user(token=token, db=database)

    assert exc_info.value.status_code == 401
    assert tenant_context == []
