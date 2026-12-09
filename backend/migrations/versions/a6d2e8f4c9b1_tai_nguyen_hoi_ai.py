"""thu vien tai nguyen M5: nhat ky Hoi AI tren trang tai lieu

Revision ID: a6d2e8f4c9b1
Revises: f1c7d3a9b2e5
"""

import sqlalchemy as sa
from alembic import op

revision = "a6d2e8f4c9b1"
down_revision = "f1c7d3a9b2e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("question", sa.String(500), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("answerable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("locked_hint", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("full_access", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("provider", sa.String(20), nullable=False, server_default=""),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_resource_questions_resource_id", "resource_questions", ["resource_id"])
    op.create_index("ix_resource_questions_created_at", "resource_questions", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_resource_questions_created_at", "resource_questions")
    op.drop_index("ix_resource_questions_resource_id", "resource_questions")
    op.drop_table("resource_questions")
