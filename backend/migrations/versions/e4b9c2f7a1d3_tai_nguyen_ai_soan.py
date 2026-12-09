"""thu vien tai nguyen M3: chu nguon (phu de, chu slide) + ban AI soan playbook cho duyet

Revision ID: e4b9c2f7a1d3
Revises: d8e2a6c4f1b7
Create Date: 2026-12-09 17:00:00.000000

Bảng mới, không đụng dữ liệu cũ.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e4b9c2f7a1d3'
down_revision: Union[str, Sequence[str], None] = 'd8e2a6c4f1b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'resource_sources',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('filename', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('segments', sa.JSON(), nullable=False),
        sa.Column('chars', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('redactions', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('resource_id', 'kind', name='uq_resource_source_kind'),
    )
    op.create_index('ix_resource_sources_resource_id', 'resource_sources', ['resource_id'])

    op.create_table(
        'resource_playbooks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False, server_default='queued'),
        sa.Column('data', sa.JSON(), nullable=True),
        sa.Column('flags', sa.JSON(), nullable=False),
        sa.Column('error', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('provider', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('model', sa.String(length=80), nullable=False, server_default=''),
        sa.Column('input_tokens', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('output_tokens', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('cost_usd', sa.Float(), nullable=False, server_default='0'),
        sa.Column('requested_by_id', sa.Integer(), nullable=True),
        sa.Column('reviewed_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['requested_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['reviewed_by_id'], ['admin_users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_resource_playbooks_resource_id', 'resource_playbooks', ['resource_id'])
    op.create_index('ix_resource_playbooks_status', 'resource_playbooks', ['status'])
    op.create_index('ix_resource_playbooks_created_at', 'resource_playbooks', ['created_at'])


def downgrade() -> None:
    op.drop_table('resource_playbooks')
    op.drop_table('resource_sources')
