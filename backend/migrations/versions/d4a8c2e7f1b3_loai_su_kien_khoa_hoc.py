"""loai su kien: Xuc tien thuong mai / Khoa hoc

Revision ID: d4a8c2e7f1b3
Revises: c3e7a1d9b5f2
Create Date: 2026-12-15 20:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd4a8c2e7f1b3'
down_revision: Union[str, Sequence[str], None] = 'c3e7a1d9b5f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_STR = [("area", 120), ("duration", 120), ("instructor_name", 120), ("instructor_photo", 500), ("prereq_confirm", 300)]
_TEXT = ["instructor_bio", "fee_includes", "audience", "curriculum", "preparation", "benefits", "refund_policy"]


def upgrade() -> None:
    op.add_column("events", sa.Column("event_type", sa.String(16), nullable=False, server_default="trade"))
    for name, n in _STR:
        op.add_column("events", sa.Column(name, sa.String(n), nullable=False, server_default=""))
    for name in _TEXT:
        op.add_column("events", sa.Column(name, sa.Text(), nullable=False, server_default=""))
    op.add_column("event_registrations", sa.Column("extra", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("event_registrations", "extra")
    for name in [*_TEXT, *(n for n, _ in _STR), "event_type"]:
        op.drop_column("events", name)
