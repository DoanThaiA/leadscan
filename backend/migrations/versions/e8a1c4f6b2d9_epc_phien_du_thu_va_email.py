"""Lưu phiên dự thử và theo dõi hai thư EPC riêng biệt.

Revision ID: e8a1c4f6b2d9
Revises: c6f2a9d4e7b1
"""

import sqlalchemy as sa
from alembic import op

revision = "e8a1c4f6b2d9"
down_revision = "c6f2a9d4e7b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("epc_applications") as batch:
        batch.add_column(sa.Column("guest_event_id", sa.Integer()))
        batch.create_foreign_key("fk_epc_app_guest_event", "events", ["guest_event_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_epc_applications_guest_event_id", ["guest_event_id"])
        batch.add_column(sa.Column("guest_event_title", sa.String(200), nullable=False, server_default=""))
        batch.add_column(sa.Column("receipt_sent_at", sa.DateTime()))
        batch.add_column(sa.Column("notice_sent_at", sa.DateTime()))


def downgrade() -> None:
    with op.batch_alter_table("epc_applications") as batch:
        batch.drop_column("notice_sent_at")
        batch.drop_column("receipt_sent_at")
        batch.drop_column("guest_event_title")
        batch.drop_index("ix_epc_applications_guest_event_id")
        batch.drop_constraint("fk_epc_app_guest_event", type_="foreignkey")
        batch.drop_column("guest_event_id")
