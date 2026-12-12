"""Biểu quyết, bầu cử và khiếu nại EPC.

Revision ID: b85fec219ac3
Revises: f49b61ce724a
"""

import sqlalchemy as sa
from alembic import op

revision = "b85fec219ac3"
down_revision = "f49b61ce724a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("epc_needs", sa.Column("public_summary", sa.String(600), nullable=False, server_default=""))
    op.add_column("epc_needs", sa.Column("public_approved", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("epc_applications") as batch:
        batch.add_column(sa.Column("waiting_for_seat", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("review_started_at", sa.DateTime()))
        batch.add_column(sa.Column("international_partner_id", sa.Integer()))
        batch.create_foreign_key("fk_epc_application_international_partner", "epc_international_partners",
                                 ["international_partner_id"], ["id"])
    op.create_table(
        "epc_ballots", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False), sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False), sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("eligible_ids", sa.JSON(), nullable=False), sa.Column("excluded_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False), sa.Column("closes_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_epc_ballots_chapter_id", "epc_ballots", ["chapter_id"])
    op.create_table(
        "epc_ballot_nominations",
        sa.Column("ballot_id", sa.Integer(), sa.ForeignKey("epc_ballots.id"), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), primary_key=True),
        sa.Column("statement", sa.Text(), nullable=False),
    )
    op.create_table(
        "epc_votes", sa.Column("ballot_id", sa.Integer(), sa.ForeignKey("epc_ballots.id"), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), primary_key=True),
        sa.Column("choice", sa.Integer(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_cases", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False), sa.Column("notice", sa.Text(), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False), sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("appeal", sa.Text(), nullable=False), sa.Column("final_decision", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("reply_by", sa.DateTime()),
        sa.Column("decided_at", sa.DateTime()), sa.Column("final_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in ("chapter_id", "account_id"):
        op.create_index(f"ix_epc_cases_{column}", "epc_cases", [column])


def downgrade() -> None:
    with op.batch_alter_table("epc_applications") as batch:
        batch.drop_constraint("fk_epc_application_international_partner", type_="foreignkey")
        batch.drop_column("international_partner_id")
        batch.drop_column("review_started_at")
        batch.drop_column("waiting_for_seat")
    for table in ("epc_cases", "epc_votes", "epc_ballot_nominations", "epc_ballots"):
        op.drop_table(table)
    op.drop_column("epc_needs", "public_approved")
    op.drop_column("epc_needs", "public_summary")
