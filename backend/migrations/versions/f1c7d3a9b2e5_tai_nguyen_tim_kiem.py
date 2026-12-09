"""thu vien tai nguyen M4: chi muc tim kiem (doan noi dung) + vector tai lieu + the nganh -> nganh co hoi

Revision ID: f1c7d3a9b2e5
Revises: e4b9c2f7a1d3
"""

import sqlalchemy as sa
from alembic import op

revision = "f1c7d3a9b2e5"
down_revision = "e4b9c2f7a1d3"
branch_labels = None
depends_on = None


def _vector_col(name: str) -> sa.Column:
    if op.get_bind().dialect.name == "postgresql":
        from pgvector.sqlalchemy import VECTOR

        return sa.Column(name, VECTOR(1024), nullable=True)
    return sa.Column(name, sa.JSON(), nullable=True)


def upgrade() -> None:
    op.add_column("resource_tags", sa.Column("opp_industry", sa.String(60), nullable=False, server_default=""))
    op.add_column("resources", sa.Column("indexed_at", sa.DateTime(), nullable=True))
    op.add_column("resources", _vector_col("embedding"))
    op.add_column("resources", sa.Column("embedding_model", sa.String(80), nullable=False, server_default=""))
    op.add_column("resources", sa.Column("embedding_sha", sa.String(40), nullable=False, server_default=""))
    op.create_table(
        "resource_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ord", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(12), nullable=False),
        sa.Column("ref", sa.Integer(), nullable=True),
        sa.Column("at", sa.Integer(), nullable=True),
        sa.Column("slide", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("folded", sa.Text(), nullable=False),
        sa.Column("public", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_resource_chunks_resource_id", "resource_chunks", ["resource_id"])
    # tài liệu cũ: indexed_at = NULL → việc nền "resource-index" dựng chỉ mục trong lần chạy kế tiếp


def downgrade() -> None:
    op.drop_index("ix_resource_chunks_resource_id", "resource_chunks")
    op.drop_table("resource_chunks")
    for col in ("embedding_sha", "embedding_model", "embedding", "indexed_at"):
        op.drop_column("resources", col)
    op.drop_column("resource_tags", "opp_industry")
