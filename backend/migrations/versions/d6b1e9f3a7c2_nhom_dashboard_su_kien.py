"""dang ky su kien: nhom tren dashboard cong khai do ban to chuc chon tay

Revision ID: d6b1e9f3a7c2
Revises: c4f8a2d6e1b9
Create Date: 2026-12-01 15:00:00.000000

Trống = hệ thống tự xếp nhóm theo nhu cầu (services/event_dashboard.py).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd6b1e9f3a7c2'
down_revision: Union[str, Sequence[str], None] = 'c4f8a2d6e1b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("event_registrations", sa.Column("board_group", sa.String(length=40), server_default="", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("event_registrations", schema=None) as batch_op:
        batch_op.drop_column("board_group")
