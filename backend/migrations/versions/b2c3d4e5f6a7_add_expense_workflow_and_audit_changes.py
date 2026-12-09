"""add expense workflow and audit changes

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-09 11:36:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'expenses',
        sa.Column(
            'status',
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
    )
    op.add_column(
        'expenses',
        sa.Column('created_by', sa.UUID(), nullable=True),
    )
    op.add_column(
        'expenses',
        sa.Column('approved_by', sa.UUID(), nullable=True),
    )
    op.add_column(
        'expenses',
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'expenses',
        sa.Column(
            'is_deleted',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('false'),
        ),
    )
    op.add_column(
        'expenses',
        sa.Column('deleted_by', sa.UUID(), nullable=True),
    )
    op.add_column(
        'expenses',
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    )

    op.create_foreign_key(
        'fk_expenses_created_by_users',
        'expenses',
        'users',
        ['created_by'],
        ['id'],
    )
    op.create_foreign_key(
        'fk_expenses_approved_by_users',
        'expenses',
        'users',
        ['approved_by'],
        ['id'],
    )
    op.create_foreign_key(
        'fk_expenses_deleted_by_users',
        'expenses',
        'users',
        ['deleted_by'],
        ['id'],
    )

    op.create_index('ix_expenses_created_by', 'expenses', ['created_by'], unique=False)
    op.create_index('ix_expenses_approved_by', 'expenses', ['approved_by'], unique=False)
    op.create_index('ix_expenses_deleted_by', 'expenses', ['deleted_by'], unique=False)

    op.create_check_constraint(
        'ck_expenses_status',
        'expenses',
        "status IN ('pending', 'approved', 'rejected')",
    )

    op.add_column(
        'audit_logs',
        sa.Column('changes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('audit_logs', 'changes')

    op.drop_constraint('ck_expenses_status', 'expenses', type_='check')
    op.drop_index('ix_expenses_deleted_by', table_name='expenses')
    op.drop_index('ix_expenses_approved_by', table_name='expenses')
    op.drop_index('ix_expenses_created_by', table_name='expenses')
    op.drop_constraint('fk_expenses_deleted_by_users', 'expenses', type_='foreignkey')
    op.drop_constraint('fk_expenses_approved_by_users', 'expenses', type_='foreignkey')
    op.drop_constraint('fk_expenses_created_by_users', 'expenses', type_='foreignkey')

    op.drop_column('expenses', 'deleted_at')
    op.drop_column('expenses', 'deleted_by')
    op.drop_column('expenses', 'is_deleted')
    op.drop_column('expenses', 'approved_at')
    op.drop_column('expenses', 'approved_by')
    op.drop_column('expenses', 'created_by')
    op.drop_column('expenses', 'status')
