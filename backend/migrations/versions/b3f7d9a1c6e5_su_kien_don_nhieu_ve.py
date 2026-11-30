"""su kien: 1 don dang ky mua duoc nhieu loai ve, moi loai co so luong

Revision ID: b3f7d9a1c6e5
Revises: a8e2c5f1d7b4
Create Date: 2026-11-30 14:00:00.000000

Đăng ký đã nhận thành đơn 1 vé: giữ nguyên hạng vé và số tiền đã đăng ký.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b3f7d9a1c6e5'
down_revision: Union[str, Sequence[str], None] = 'a8e2c5f1d7b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


regs = sa.table(
    "event_registrations",
    sa.column("id", sa.Integer),
    sa.column("amount", sa.Integer),
    sa.column("ticket_id", sa.String),
    sa.column("ticket_name", sa.String),
    sa.column("items", sa.JSON),
    sa.column("ticket_summary", sa.Text),
)


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column("event_registrations", sa.Column("items", sa.JSON(), nullable=True))
    op.add_column("event_registrations", sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("event_registrations", sa.Column("ticket_summary", sa.Text(), nullable=False, server_default=""))
    rows = bind.execute(sa.select(regs.c.id, regs.c.ticket_id, regs.c.ticket_name, regs.c.amount)).all()
    for rid, ticket_id, name, amount in rows:
        items = [{"id": ticket_id, "name": name, "price": int(amount or 0), "qty": 1}]
        bind.execute(regs.update().where(regs.c.id == rid).values(items=items, ticket_summary=f"1 × {name}"))
    with op.batch_alter_table("event_registrations") as b:
        b.alter_column("items", existing_type=sa.JSON(), nullable=False)
        b.drop_column("ticket_id")
        b.drop_column("ticket_name")


def downgrade() -> None:
    """Quay về mỗi đơn 1 hạng vé: giữ hạng đầu tiên và số tiền cả đơn. Số lượng vé bị mất."""
    bind = op.get_bind()
    op.add_column("event_registrations", sa.Column("ticket_id", sa.String(20), nullable=False, server_default=""))
    op.add_column("event_registrations", sa.Column("ticket_name", sa.String(100), nullable=False, server_default=""))
    # regs.c.items là hàm sẵn có của bộ cột → phải gọi cột bằng ["items"]
    for rid, items in bind.execute(sa.select(regs.c.id, regs.c["items"])).all():
        if not items:
            continue
        name = ", ".join(x["name"] for x in items)[:100]
        bind.execute(regs.update().where(regs.c.id == rid).values(ticket_id=items[0]["id"], ticket_name=name))
    with op.batch_alter_table("event_registrations") as b:
        b.drop_column("items")
        b.drop_column("quantity")
        b.drop_column("ticket_summary")
