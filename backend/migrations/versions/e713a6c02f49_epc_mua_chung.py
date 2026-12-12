"""Mua chung, báo giá, đăng ký chương trình và đề xuất giải pháp EPC.

Revision ID: e713a6c02f49
Revises: d416cb9a7e25
"""

import sqlalchemy as sa
from alembic import op

revision = "e713a6c02f49"
down_revision = "d416cb9a7e25"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "epc_programs", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("kind", sa.String(15), nullable=False), sa.Column("title", sa.String(180), nullable=False),
        sa.Column("industry", sa.String(150), nullable=False), sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("terms", sa.Text(), nullable=False), sa.Column("disclosure", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(40), nullable=False), sa.Column("closes_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_quotes", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("epc_programs.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id")),
        sa.Column("supplier", sa.String(180), nullable=False), sa.Column("supplier_key", sa.String(180), nullable=False),
        sa.Column("price", sa.BigInteger(), nullable=False), sa.Column("offer", sa.Text(), nullable=False),
        sa.Column("commission", sa.String(500), nullable=False), sa.Column("status", sa.String(12), nullable=False),
        sa.UniqueConstraint("program_id", "supplier_key", name="uq_epc_program_supplier"),
    )
    op.create_table(
        "epc_program_commitments",
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("epc_programs.id"), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), primary_key=True),
        sa.Column("quote_id", sa.Integer(), sa.ForeignKey("epc_quotes.id")),
        sa.Column("quantity", sa.Integer(), nullable=False), sa.Column("note", sa.Text(), nullable=False),
        sa.Column("agreed_at", sa.DateTime(), nullable=False), sa.Column("withdrawn_at", sa.DateTime()),
    )
    op.create_table(
        "epc_solutions", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False), sa.Column("industry", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False), sa.Column("commission", sa.String(500), nullable=False),
        sa.Column("status", sa.String(12), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for table, column in (("epc_programs", "chapter_id"), ("epc_quotes", "program_id"),
                          ("epc_solutions", "account_id"), ("epc_solutions", "chapter_id")):
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table in ("epc_solutions", "epc_program_commitments", "epc_quotes", "epc_programs"):
        op.drop_table(table)
