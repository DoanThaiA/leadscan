"""Quản trị: khoá kết nối AI (MCP quản trị) để hỏi đáp & sửa cơ hội, bài viết, sự kiện qua Claude

Revision ID: e7a2c9f4b1d6
Revises: d5e9a3c7b1f4
Create Date: 2026-12-03 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e7a2c9f4b1d6'
down_revision: Union[str, Sequence[str], None] = 'd5e9a3c7b1f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'admin_mcp_tokens',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('admin_users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False, unique=True),
        sa.Column('hint', sa.String(length=16), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.Column('last_client', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_admin_mcp_tokens_user_id', 'admin_mcp_tokens', ['user_id'])
    op.create_index('ix_admin_mcp_tokens_revoked_at', 'admin_mcp_tokens', ['revoked_at'])


def downgrade() -> None:
    op.drop_index('ix_admin_mcp_tokens_revoked_at', table_name='admin_mcp_tokens')
    op.drop_index('ix_admin_mcp_tokens_user_id', table_name='admin_mcp_tokens')
    op.drop_table('admin_mcp_tokens')
