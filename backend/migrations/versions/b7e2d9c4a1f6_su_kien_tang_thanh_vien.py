"""su kien: tang tai khoan thanh vien + diem vi kem ve da thanh toan

Revision ID: b7e2d9c4a1f6
Revises: a3d8f1c6e9b2
Create Date: 2026-12-07 10:00:00.000000

events.grant_membership: bật thì đăng ký đã thanh toán được tặng tài khoản thành viên LeadScan 1 năm + điểm ví bằng
tiền vé (services/event_membership.py). Bật sẵn cho sự kiện đang có của LeadScan; c89 / epc để tắt (tiền vé về
tài khoản ban tổ chức). Bật cờ không tự cộng cho đăng ký cũ — chạy bù bằng `python -m app.cli event-members`.

event_registrations: tax_code (MST khách nhập, không bắt buộc) và các cột theo dõi lần tặng: member_company_id,
member_points (đã duyệt), member_points_due (chờ duyệt), member_short (thu hồi thiếu), member_points_by_id,
member_granted_at, member_mail_sent_at, member_new_account, member_note.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b7e2d9c4a1f6'
down_revision: Union[str, Sequence[str], None] = 'a3d8f1c6e9b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("events", sa.Column("grant_membership", sa.Boolean(), nullable=False, server_default=sa.false()))
    t = sa.table("events", sa.column("site", sa.String), sa.column("grant_membership", sa.Boolean))
    op.execute(t.update().where(t.c.site == "leadscan").values(grant_membership=True))

    with op.batch_alter_table("event_registrations", schema=None) as b:
        b.add_column(sa.Column("tax_code", sa.String(length=20), nullable=False, server_default=""))
        b.add_column(sa.Column("member_company_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("member_points", sa.BigInteger(), nullable=False, server_default="0"))
        b.add_column(sa.Column("member_points_due", sa.BigInteger(), nullable=False, server_default="0"))
        b.add_column(sa.Column("member_short", sa.BigInteger(), nullable=False, server_default="0"))
        b.add_column(sa.Column("member_points_by_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("member_granted_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("member_mail_sent_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("member_new_account", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("member_note", sa.String(length=300), nullable=False, server_default=""))
        b.create_index("ix_event_registrations_member_company_id", ["member_company_id"])
        b.create_foreign_key(
            "fk_event_registrations_member_company_id", "companies", ["member_company_id"], ["id"], ondelete="SET NULL"
        )
        b.create_foreign_key(
            "fk_event_registrations_member_points_by_id", "admin_users", ["member_points_by_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("event_registrations", schema=None) as b:
        b.drop_constraint("fk_event_registrations_member_points_by_id", type_="foreignkey")
        b.drop_constraint("fk_event_registrations_member_company_id", type_="foreignkey")
        b.drop_index("ix_event_registrations_member_company_id")
        for c in ("member_note", "member_new_account", "member_mail_sent_at", "member_granted_at", "member_points_by_id",
                  "member_short", "member_points_due", "member_points", "member_company_id", "tax_code"):
            b.drop_column(c)
    with op.batch_alter_table("events", schema=None) as b:
        b.drop_column("grant_membership")
