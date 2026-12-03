"""Khảo sát nhu cầu đào tạo AI (/khao-sat-dao-tao-ai): bảng training_surveys

Dùng chung quyền training.* với đăng ký đào tạo.

Revision ID: d5e9a3c7b1f4
Revises: c4d8e2f6a1b3
Create Date: 2026-12-03 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd5e9a3c7b1f4'
down_revision: Union[str, Sequence[str], None] = 'c4d8e2f6a1b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'training_surveys',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('status', sa.String(length=16), nullable=False, server_default='new'),
        sa.Column('company_name', sa.String(length=200), nullable=False),
        sa.Column('contact_name', sa.String(length=100), nullable=False),
        sa.Column('email', sa.String(length=150), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('industry', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('ai_usage', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('learners', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('mode', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('answers', sa.JSON(), nullable=False),
        sa.Column('source', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('utm_source', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('utm_medium', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('utm_campaign', sa.String(length=150), nullable=False, server_default=''),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('ip', sa.String(length=64), nullable=False, server_default=''),
        sa.Column('user_agent', sa.String(length=300), nullable=False, server_default=''),
        sa.Column('email_sent_at', sa.DateTime(), nullable=True),
        sa.Column('receipt_sent_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_training_surveys_status', 'training_surveys', ['status'])
    op.create_index('ix_training_surveys_created_at', 'training_surveys', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_training_surveys_created_at', table_name='training_surveys')
    op.drop_index('ix_training_surveys_status', table_name='training_surveys')
    op.drop_table('training_surveys')
