"""add rbac staff and super admin columns

Revision ID: a1b2c3d4e5f6
Revises: 533f7c7167df
Create Date: 2026-12-09 11:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '533f7c7167df'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column(
            'is_super_admin',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('false'),
        ),
    )

    op.add_column(
        'gym_users',
        sa.Column(
            'is_active',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('true'),
        ),
    )
    op.add_column(
        'gym_users',
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('now()'),
        ),
    )

    # Normalize existing 'gym_owner' rows to 'owner' before enforcing CHECK constraint.
    op.execute("UPDATE gym_users SET role = 'owner' WHERE role = 'gym_owner'")

    op.create_check_constraint(
        'ck_gym_users_role',
        'gym_users',
        "role IN ('owner', 'manager', 'receptionist')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_gym_users_role', 'gym_users', type_='check')
    op.execute("UPDATE gym_users SET role = 'gym_owner' WHERE role = 'owner'")
    op.drop_column('gym_users', 'updated_at')
    op.drop_column('gym_users', 'is_active')
    op.drop_column('users', 'is_super_admin')
