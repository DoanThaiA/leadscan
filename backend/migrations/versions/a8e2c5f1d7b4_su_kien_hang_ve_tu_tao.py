"""su kien: hang ve tu tao (ten + gia) thay cho 2 muc phi co dinh thanh vien CLB / khach moi

Revision ID: a8e2c5f1d7b4
Revises: f9b3d6a1c8e2
Create Date: 2026-11-30 09:00:00.000000

Sự kiện đang có: 2 mức phí cũ thành 2 hạng vé cùng tên và giá (id "member" / "guest").
Đăng ký đã nhận: giữ nguyên số tiền, ghi thêm tên hạng vé đã chọn.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a8e2c5f1d7b4'
down_revision: Union[str, Sequence[str], None] = 'f9b3d6a1c8e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


MEMBER = "Thành viên CLB"
GUEST = "Khách mời ngoài CLB"

events = sa.table(
    "events",
    sa.column("id", sa.Integer),
    sa.column("fee_member", sa.Integer),
    sa.column("fee_guest", sa.Integer),
    sa.column("ticket_types", sa.JSON),
)
regs = sa.table(
    "event_registrations",
    sa.column("ticket_id", sa.String),
    sa.column("ticket_name", sa.String),
)


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column("events", sa.Column("ticket_types", sa.JSON(), nullable=True))
    for eid, member, guest in bind.execute(sa.select(events.c.id, events.c.fee_member, events.c.fee_guest)).all():
        types = [
            {"id": "member", "name": MEMBER, "price": int(member or 0), "note": ""},
            {"id": "guest", "name": GUEST, "price": int(guest or 0), "note": ""},
        ]
        bind.execute(events.update().where(events.c.id == eid).values(ticket_types=types))
    with op.batch_alter_table("events") as b:
        b.alter_column("ticket_types", existing_type=sa.JSON(), nullable=False)
        b.drop_column("fee_member")
        b.drop_column("fee_guest")

    with op.batch_alter_table("event_registrations") as b:
        b.alter_column(
            "attendee_type", new_column_name="ticket_id",
            existing_type=sa.String(10), type_=sa.String(20), existing_nullable=False,
        )
        b.add_column(sa.Column("ticket_name", sa.String(100), nullable=False, server_default=""))
    bind.execute(regs.update().where(regs.c.ticket_id == "member").values(ticket_name=MEMBER))
    bind.execute(regs.update().where(regs.c.ticket_id == "guest").values(ticket_name=GUEST))


def downgrade() -> None:
    """Quay về 2 mức phí: lấy hạng "member" / "guest" (không còn thì lấy 2 hạng đầu). Hạng vé tự tạo thêm bị mất."""
    bind = op.get_bind()
    with op.batch_alter_table("events") as b:
        b.add_column(sa.Column("fee_member", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("fee_guest", sa.Integer(), nullable=False, server_default="0"))
    for eid, types in bind.execute(sa.select(events.c.id, events.c.ticket_types)).all():
        types = types or []
        by_id = {t["id"]: t["price"] for t in types}
        first = types[0]["price"] if types else 0
        second = types[1]["price"] if len(types) > 1 else first
        bind.execute(
            events.update()
            .where(events.c.id == eid)
            .values(fee_member=by_id.get("member", first), fee_guest=by_id.get("guest", second))
        )
    with op.batch_alter_table("events") as b:
        b.drop_column("ticket_types")

    # cột cũ chỉ dài 10 ký tự và chỉ hiểu "member" / "guest"
    bind.execute(regs.update().where(regs.c.ticket_id.notin_(["member", "guest"])).values(ticket_id="guest"))
    with op.batch_alter_table("event_registrations") as b:
        b.drop_column("ticket_name")
        b.alter_column(
            "ticket_id", new_column_name="attendee_type",
            existing_type=sa.String(20), type_=sa.String(10), existing_nullable=False,
        )
