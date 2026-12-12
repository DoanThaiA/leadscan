"""Nhu cầu, cơ hội kinh doanh và gặp 1-1 EPC.

Revision ID: c3e605b9a7d1
Revises: a2d8c5f1b6e4
"""

import sqlalchemy as sa
from alembic import op

revision = "c3e605b9a7d1"
down_revision = "a2d8c5f1b6e4"
branch_labels = None
depends_on = None


def _account(name: str):
    return sa.Column(name, sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "epc_needs", sa.Column("id", sa.Integer(), primary_key=True), _account("account_id"),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False), sa.Column("title", sa.String(180), nullable=False),
        sa.Column("industry", sa.String(180), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.Column("closed_at", sa.DateTime()), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_referrals", sa.Column("id", sa.Integer(), primary_key=True), _account("sender_id"), _account("recipient_id"),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False), sa.Column("category", sa.String(30), nullable=False),
        sa.Column("contact", sa.String(450), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.Column("value", sa.BigInteger()), sa.Column("temperature", sa.String(12), nullable=False),
        sa.Column("privacy", sa.String(12), nullable=False), sa.Column("status", sa.String(20), nullable=False),
        sa.Column("first_reply_at", sa.DateTime()), sa.Column("deadline_at", sa.DateTime(), nullable=False),
        sa.Column("response", sa.Text(), nullable=False), sa.Column("dispute", sa.Text(), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=False),
        sa.Column("resolved_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_one_to_one", sa.Column("id", sa.Integer(), primary_key=True), _account("proposer_id"), _account("partner_id"),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False), sa.Column("duration", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(12), nullable=False), sa.Column("place", sa.String(350), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False), sa.Column("status", sa.String(12), nullable=False),
        sa.Column("completed_at", sa.DateTime()), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for table, columns in (
        ("epc_needs", ("account_id", "chapter_id")),
        ("epc_referrals", ("sender_id", "recipient_id", "chapter_id", "deadline_at")),
        ("epc_one_to_one", ("proposer_id", "partner_id", "chapter_id")),
    ):
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table in ("epc_one_to_one", "epc_referrals", "epc_needs"):
        op.drop_table(table)
