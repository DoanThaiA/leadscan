"""Đào tạo, báo cáo, nhóm chuỗi giá trị và quốc tế EPC.

Revision ID: f49b61ce724a
Revises: e713a6c02f49
"""

import sqlalchemy as sa
from alembic import op

revision = "f49b61ce724a"
down_revision = "e713a6c02f49"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "epc_international_partners", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("company", sa.String(200), nullable=False), sa.Column("country", sa.String(100), nullable=False),
        sa.Column("registration", sa.String(250), nullable=False), sa.Column("representative", sa.String(180), nullable=False),
        sa.Column("references", sa.Text(), nullable=False), sa.Column("screening", sa.Text(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime()), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_activities", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False), sa.Column("title", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False), sa.Column("content", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime()), sa.Column("ends_at", sa.DateTime()),
        sa.Column("venue", sa.String(200), nullable=False), sa.Column("language", sa.String(12), nullable=False),
        sa.Column("partner_id", sa.Integer(), sa.ForeignKey("epc_international_partners.id")),
        sa.Column("published_at", sa.DateTime()), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_activity_members",
        sa.Column("activity_id", sa.Integer(), sa.ForeignKey("epc_activities.id"), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), primary_key=True),
        sa.Column("joined_at", sa.DateTime(), nullable=False), sa.Column("completed_at", sa.DateTime()),
    )
    op.create_table(
        "epc_group_messages", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("activity_id", sa.Integer(), sa.ForeignKey("epc_activities.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for table, column in (("epc_international_partners", "chapter_id"), ("epc_activities", "chapter_id"), ("epc_group_messages", "activity_id")):
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table in ("epc_group_messages", "epc_activity_members", "epc_activities", "epc_international_partners"):
        op.drop_table(table)
