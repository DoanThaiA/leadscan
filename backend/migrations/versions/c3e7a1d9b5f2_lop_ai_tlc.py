"""lop AI cho Tap doan TLC (tlc.leadscan.net): lop + ghi danh

Revision ID: c3e7a1d9b5f2
Revises: b85fec219ac3
Create Date: 2026-12-14 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c3e7a1d9b5f2'
down_revision: Union[str, Sequence[str], None] = 'b85fec219ac3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tlc_classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("slug", name="uq_tlc_classes_slug"),
    )
    op.create_table(
        "tlc_enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("tlc_classes.id", ondelete="CASCADE", name="fk_tlc_enrollments_class_id_tlc_classes"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("department", sa.String(150), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("ip", sa.String(64), nullable=False),
        sa.Column("user_agent", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_tlc_enrollments_class_id", "tlc_enrollments", ["class_id"])
    op.create_index("ix_tlc_enrollments_status", "tlc_enrollments", ["status"])
    op.create_index("ix_tlc_enrollments_created_at", "tlc_enrollments", ["created_at"])


def downgrade() -> None:
    op.drop_table("tlc_enrollments")
    op.drop_table("tlc_classes")
