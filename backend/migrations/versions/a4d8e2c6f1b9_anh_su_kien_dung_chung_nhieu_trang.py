"""anh su kien dung chung giua cac trang: su kien cung ten + cung ngay o leadscan / c89 / epc dung chung 1 bo anh

Revision ID: a4d8e2c6f1b9
Revises: e7c3a9d1f5b2
Create Date: 2026-12-08 10:00:00.000000

events.photo_owner_id: sự kiện giữ ảnh của nhóm (NULL = tự giữ ảnh).
events.photo_shared: False = admin đã "Tách riêng", không tự gộp lại.
Gộp các sự kiện đã có do worker làm (event_photo_groups.link_all trong lượt dọn ảnh 30 phút), không làm trong migration.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a4d8e2c6f1b9'
down_revision: Union[str, Sequence[str], None] = 'e7c3a9d1f5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('events') as b:
        b.add_column(sa.Column('photo_owner_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('photo_shared', sa.Boolean(), nullable=False, server_default=sa.true()))
        b.create_foreign_key('fk_events_photo_owner_id', 'events', ['photo_owner_id'], ['id'], ondelete='SET NULL')
        b.create_index('ix_events_photo_owner_id', ['photo_owner_id'])


def downgrade() -> None:
    with op.batch_alter_table('events') as b:
        b.drop_index('ix_events_photo_owner_id')
        b.drop_constraint('fk_events_photo_owner_id', type_='foreignkey')
        b.drop_column('photo_shared')
        b.drop_column('photo_owner_id')
