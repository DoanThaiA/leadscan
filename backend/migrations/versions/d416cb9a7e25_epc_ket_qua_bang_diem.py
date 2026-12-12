"""Kết quả, bảng điểm kỳ và tài liệu hội viên EPC.

Revision ID: d416cb9a7e25
Revises: c3e605b9a7d1
"""

import sqlalchemy as sa
from alembic import op

revision = "d416cb9a7e25"
down_revision = "c3e605b9a7d1"
branch_labels = None
depends_on = None


def _identity():
    return sa.Column("id", sa.Integer(), primary_key=True)


def _chapter():
    return sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False)


def _account():
    return sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "epc_results", _identity(), _chapter(), _account(),
        sa.Column("referral_id", sa.Integer(), sa.ForeignKey("epc_referrals.id")),
        sa.Column("kind", sa.String(12), nullable=False), sa.Column("title", sa.String(180), nullable=False),
        sa.Column("value", sa.BigInteger(), nullable=False), sa.Column("happened_on", sa.Date(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False), sa.Column("status", sa.String(18), nullable=False),
        sa.Column("public_consent", sa.Boolean(), nullable=False), sa.Column("story", sa.Text(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime()), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_scores", _identity(), _chapter(), _account(),
        sa.Column("period", sa.String(7), nullable=False), sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("closed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL")),
        sa.Column("closed_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("chapter_id", "account_id", "period", name="uq_epc_member_period_score"),
    )
    op.create_table(
        "epc_documents", _identity(), _chapter(),
        sa.Column("title", sa.String(180), nullable=False), sa.Column("content", sa.Text(), nullable=False),
        sa.Column("version", sa.String(40), nullable=False), sa.Column("privacy", sa.String(12), nullable=False),
        sa.Column("terms", sa.Text(), nullable=False), sa.Column("allowed_ids", sa.JSON(), nullable=False),
        sa.Column("referral_id", sa.Integer(), sa.ForeignKey("epc_referrals.id"), unique=True),
        sa.Column("published", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_document_access",
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("epc_documents.id"), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), primary_key=True),
        sa.Column("signed_as", sa.String(150), nullable=False),
        sa.Column("signed_at", sa.DateTime()), sa.Column("opened_at", sa.DateTime()),
    )
    for table in ("epc_results", "epc_scores", "epc_documents"):
        op.create_index(f"ix_{table}_chapter_id", table, ["chapter_id"])
    for table in ("epc_results", "epc_scores"):
        op.create_index(f"ix_{table}_account_id", table, ["account_id"])


def downgrade() -> None:
    for table in ("epc_document_access", "epc_documents", "epc_scores", "epc_results"):
        op.drop_table(table)
