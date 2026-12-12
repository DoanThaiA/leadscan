"""Tài khoản hội viên EPC, phân quyền Chi hội và hội phí.

Revision ID: f1c7e4b9a3d2
Revises: e8a1c4f6b2d9
"""

from alembic import op
import sqlalchemy as sa

revision = "f1c7e4b9a3d2"
down_revision = "e8a1c4f6b2d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "epc_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("club_members.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("email", sa.String(150), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(200)),
        sa.Column("activated_at", sa.DateTime()),
        sa.Column("founding_at", sa.DateTime()),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("public_profile", sa.Boolean(), nullable=False),
        sa.Column("introduction", sa.Text(), nullable=False),
        sa.Column("representatives", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_access_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(12), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_epc_access_tokens_account_id", "epc_access_tokens", ["account_id"])
    op.create_index("ix_epc_access_tokens_expires_at", "epc_access_tokens", ["expires_at"])
    op.create_table(
        "epc_staff_chapters",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "epc_fees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("code", sa.String(25), nullable=False, unique=True),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("bank_bin", sa.String(6), nullable=False),
        sa.Column("bank_account", sa.String(30), nullable=False),
        sa.Column("bank_name", sa.String(120), nullable=False),
        sa.Column("bank_reference", sa.String(120), unique=True),
        sa.Column("paid_at", sa.DateTime()),
        sa.Column("paid_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL")),
        sa.Column("cancelled_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_epc_fees_account_id", "epc_fees", ["account_id"])
    op.create_index("ix_epc_fees_chapter_id", "epc_fees", ["chapter_id"])


def downgrade() -> None:
    for table in ("epc_fees", "epc_staff_chapters", "epc_access_tokens", "epc_accounts"):
        op.drop_table(table)
