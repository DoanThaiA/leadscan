"""Đăng nhập bằng Google: bảng google_accounts, google_pending_sessions

Revision ID: b7e3c9a1d5f2
Revises: a2d6f8c4e1b9
Create Date: 2026-12-02 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7e3c9a1d5f2'
down_revision: Union[str, Sequence[str], None] = 'a2d6f8c4e1b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'google_accounts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sub', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=150), nullable=False),
        sa.Column('full_name', sa.String(length=100), nullable=False),
        sa.Column('picture', sa.String(length=500), nullable=False),
        sa.Column('member_user_id', sa.Integer(), nullable=True),
        sa.Column('partner_user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['member_user_id'], ['member_users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['partner_user_id'], ['partner_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sub'),
        sa.UniqueConstraint('member_user_id'),
        sa.UniqueConstraint('partner_user_id'),
    )
    op.create_index(op.f('ix_google_accounts_email'), 'google_accounts', ['email'], unique=False)
    op.create_table(
        'google_pending_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('google_account_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('ip', sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(['google_account_id'], ['google_accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index(op.f('ix_google_pending_sessions_google_account_id'), 'google_pending_sessions', ['google_account_id'], unique=False)
    op.create_index(op.f('ix_google_pending_sessions_expires_at'), 'google_pending_sessions', ['expires_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_google_pending_sessions_expires_at'), table_name='google_pending_sessions')
    op.drop_index(op.f('ix_google_pending_sessions_google_account_id'), table_name='google_pending_sessions')
    op.drop_table('google_pending_sessions')
    op.drop_index(op.f('ix_google_accounts_email'), table_name='google_accounts')
    op.drop_table('google_accounts')
