"""Tin nhắn Zalo thu thập để tạo phiếu cơ hội (zalo_messages)

Revision ID: a3d8f1c6e9b2
Revises: e7a2c9f4b1d6
Create Date: 2026-12-04 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3d8f1c6e9b2'
down_revision: Union[str, Sequence[str], None] = 'e7a2c9f4b1d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'zalo_messages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('dedupe_key', sa.String(length=64), nullable=False, unique=True),
        sa.Column('source', sa.String(length=60), nullable=False, server_default=''),
        sa.Column('msg_id', sa.String(length=120), nullable=False, server_default=''),
        sa.Column('group_id', sa.String(length=120), nullable=False, server_default=''),
        sa.Column('group_name', sa.String(length=300), nullable=False, server_default=''),
        sa.Column('sender_id', sa.String(length=120), nullable=False, server_default=''),
        sa.Column('sender_name', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('sender_phone', sa.String(length=30), nullable=False, server_default=''),
        sa.Column('content', sa.Text(), nullable=False, server_default=''),
        sa.Column('msg_type', sa.String(length=30), nullable=False, server_default='text'),
        sa.Column('attachments', sa.JSON(), nullable=False),
        sa.Column('sent_at', sa.DateTime(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False, server_default='new'),
        sa.Column('claim_token', sa.String(length=40), nullable=False, server_default=''),
        sa.Column('claimed_at', sa.DateTime(), nullable=True),
        sa.Column('processed_at', sa.DateTime(), nullable=True),
        sa.Column('note', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('opportunity_id', sa.Integer(), sa.ForeignKey('opportunities.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_zalo_messages_group_id', 'zalo_messages', ['group_id'])
    op.create_index('ix_zalo_messages_sent_at', 'zalo_messages', ['sent_at'])
    op.create_index('ix_zalo_messages_claim_token', 'zalo_messages', ['claim_token'])
    op.create_index('ix_zalo_messages_opportunity_id', 'zalo_messages', ['opportunity_id'])
    op.create_index('ix_zalo_messages_created_at', 'zalo_messages', ['created_at'])
    op.create_index('ix_zalo_messages_queue', 'zalo_messages', ['status', 'created_at'])


def downgrade() -> None:
    op.drop_table('zalo_messages')
