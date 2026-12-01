"""vai tro nhan vien: quan tri vien tu tao, gan tung quyen

Revision ID: c4f8a2d6e1b9
Revises: b3f7d9a1c6e5
Create Date: 2026-12-01 09:00:00.000000

Nhân viên hiện có giữ nguyên quyền: tạo sẵn vai trò "Nhân viên" (đúng các quyền nhân viên vẫn có) và gán cho họ;
nhân viên có vai trò làm giàu theo MST được gán vai trò "Nhân viên – <vai trò làm giàu>".
Vai trò làm giàu của quản trị viên không đổi.
"""
from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c4f8a2d6e1b9'
down_revision: Union[str, Sequence[str], None] = 'b3f7d9a1c6e5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Chép cứng: migration không phụ thuộc danh mục quyền về sau
STAFF = (
    "dashboard.view companies.view companies.edit companies.account partners.view partners.edit partners.reports "
    "opportunities.view opportunities.edit opportunities.mail search_requests.view search_requests.edit "
    "submissions.view submissions.decide inbound.view inbound.edit enrich_requests.view enrich_requests.edit "
    "payments.view payments.cancel invoices.view invoices.edit promos.view payouts.view payouts.edit "
    "articles.view articles.edit jobs.view jobs.edit applications.view applications.edit events.view events.edit "
    "event_regs.view event_regs.edit event_regs.checkin"
).split()
_BASE = "a.read a.evidence batch.read"
_OPS = "run.read manual.work data.import docs.manage people.manage"
_B = "b.read b.personal b.evidence b.list"
_COMPLIANCE = "compliance.read compliance.manage"
ENRICH = {
    "quan_tri": ("Quản trị hệ thống", f"{_BASE} batch.import source.manage run.manage a.export b.export {_COMPLIANCE} {_OPS} {_B}"),
    "bien_tap": ("Biên tập dữ liệu", f"{_BASE} batch.import a.export {_OPS} {_B}"),
    "kinh_doanh": ("Nhân viên kinh doanh", f"{_BASE} b.read a.export"),
    "tham_dinh": ("Thẩm định / pháp chế", f"{_BASE} run.read a.export b.export {_COMPLIANCE} {_B}"),
    "phan_tich": ("Phân tích thị trường", _BASE),
}
DEFAULT = "Nhân viên"

roles = sa.table(
    "admin_roles", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("description", sa.String),
    sa.column("permissions", sa.JSON), sa.column("created_at", sa.DateTime), sa.column("updated_at", sa.DateTime),
)
users = sa.table(
    "admin_users", sa.column("id", sa.Integer), sa.column("role", sa.String), sa.column("role_id", sa.Integer),
    sa.column("enrich_role", sa.String), sa.column("site", sa.String),
)


def _name(enrich: str) -> str:
    return f"{DEFAULT} – {ENRICH[enrich][0]}"


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "admin_roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False, unique=True),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    with op.batch_alter_table("admin_users") as b:
        b.add_column(sa.Column("role_id", sa.Integer(), nullable=True))
        b.create_foreign_key("fk_admin_users_role_id", "admin_roles", ["role_id"], ["id"], ondelete="RESTRICT")
        b.create_index("ix_admin_users_role_id", ["role_id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    def add(name: str, description: str, perms: list[str]) -> int:
        bind.execute(roles.insert().values(name=name, description=description, permissions=sorted(perms), created_at=now, updated_at=now))
        return bind.execute(sa.select(roles.c.id).where(roles.c.name == name)).scalar_one()

    ids = {"": add(DEFAULT, "Xem và chăm sóc khách hàng, đối tác, cơ hội, nội dung; không xoá, không duyệt chi.", STAFF)}
    for uid, enrich, site in bind.execute(sa.select(users.c.id, users.c.enrich_role, users.c.site).where(users.c.role != "admin")).all():
        key = enrich if enrich in ENRICH and not site else ""
        if key not in ids:
            ids[key] = add(_name(key), "Quyền nhân viên kèm phân hệ làm giàu theo MST.", STAFF + ["enrich." + c for c in ENRICH[key][1].split()])
        bind.execute(users.update().where(users.c.id == uid).values(role_id=ids[key], enrich_role=None))


def downgrade() -> None:
    """Quay về 2 vai trò cố định: mọi nhân viên lại có ĐỦ quyền nhân viên cũ, kể cả người đang giữ vai trò hẹp hơn;
    vai trò làm giàu chỉ khôi phục được với các vai trò do migration này tạo."""
    bind = op.get_bind()
    for key in ENRICH:
        rid = bind.execute(sa.select(roles.c.id).where(roles.c.name == _name(key))).scalar()
        if rid:
            bind.execute(users.update().where(users.c.role_id == rid).values(enrich_role=key))
    with op.batch_alter_table("admin_users") as b:
        b.drop_index("ix_admin_users_role_id")
        b.drop_constraint("fk_admin_users_role_id", type_="foreignkey")
        b.drop_column("role_id")
    op.drop_table("admin_roles")
