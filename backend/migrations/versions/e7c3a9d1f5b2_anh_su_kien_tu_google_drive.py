"""anh su kien tu google drive: dan link thu muc Drive, worker lay anh ve thu vien

Revision ID: e7c3a9d1f5b2
Revises: d2b6f4a8c1e7
Create Date: 2026-12-07 21:00:00.000000

event_photo_sources: thư mục Google Drive gắn với sự kiện (link, mục ảnh, chia theo thư mục con, trạng thái lần lấy gần nhất).
event_photos.source_id / external_id: ảnh lấy từ Drive nào, mã tệp trên Drive — đồng bộ lại không lấy trùng.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e7c3a9d1f5b2'
down_revision: Union[str, Sequence[str], None] = 'd2b6f4a8c1e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'event_photo_sources',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False, server_default='gdrive'),
        sa.Column('folder_id', sa.String(200), nullable=False),
        sa.Column('resource_key', sa.String(100), nullable=False, server_default=''),
        sa.Column('url', sa.String(500), nullable=False, server_default=''),
        sa.Column('name', sa.String(200), nullable=False, server_default=''),
        sa.Column('category', sa.String(60), nullable=False, server_default=''),
        sa.Column('split_subfolders', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('status', sa.String(16), nullable=False, server_default='queued'),
        sa.Column('error', sa.String(300), nullable=False, server_default=''),
        sa.Column('found', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('added', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('skipped', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('failed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('failures', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('admin_users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('event_id', 'folder_id', name='uq_event_photo_source'),
    )
    op.create_index('ix_event_photo_sources_event_id', 'event_photo_sources', ['event_id'])
    op.create_index('ix_event_photo_sources_status', 'event_photo_sources', ['status'])
    with op.batch_alter_table('event_photos') as b:
        b.add_column(sa.Column('source_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('external_id', sa.String(200), nullable=True))
        b.create_foreign_key('fk_event_photos_source_id', 'event_photo_sources', ['source_id'], ['id'], ondelete='SET NULL')
        b.create_index('ix_event_photos_source_id', ['source_id'])
        b.create_unique_constraint('uq_event_photo_external', ['event_id', 'external_id'])


def downgrade() -> None:
    with op.batch_alter_table('event_photos') as b:
        b.drop_constraint('uq_event_photo_external', type_='unique')
        b.drop_index('ix_event_photos_source_id')
        b.drop_constraint('fk_event_photos_source_id', type_='foreignkey')
        b.drop_column('external_id')
        b.drop_column('source_id')
    op.drop_index('ix_event_photo_sources_status', table_name='event_photo_sources')
    op.drop_index('ix_event_photo_sources_event_id', table_name='event_photo_sources')
    op.drop_table('event_photo_sources')
