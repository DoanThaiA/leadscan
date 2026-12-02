"""hoi vien clb (cong c89): bang club_members

Revision ID: e2a7c5d9f4b1
Revises: d6b1e9f3a7c2
Create Date: 2026-12-02 10:00:00.000000

Danh sách hội viên CLB CEO 1989. Dữ liệu nhập từ file Excel ở /admin/hoi-vien (nút "Nhập từ Excel")
hoặc dòng lệnh: python -m app.cli import-club-members <file.xlsx>.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e2a7c5d9f4b1'
down_revision: Union[str, Sequence[str], None] = 'd6b1e9f3a7c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "club_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("site", sa.String(length=20), server_default="c89", nullable=False),
        sa.Column("stt", sa.Integer(), nullable=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("joined_on", sa.Date(), nullable=True),
        sa.Column("sponsor", sa.String(length=150), nullable=False),
        sa.Column("company", sa.String(length=255), nullable=False),
        sa.Column("gift_address", sa.Text(), nullable=False),
        sa.Column("website", sa.String(length=255), nullable=False),
        sa.Column("position", sa.String(length=200), nullable=False),
        sa.Column("industry", sa.String(length=200), nullable=False),
        sa.Column("fee_year", sa.Integer(), nullable=True),
        sa.Column("fee_amount", sa.BigInteger(), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["admin_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_club_members_site"), "club_members", ["site"], unique=False)
    op.create_index(op.f("ix_club_members_phone"), "club_members", ["phone"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_club_members_phone"), table_name="club_members")
    op.drop_index(op.f("ix_club_members_site"), table_name="club_members")
    op.drop_table("club_members")
