"""website clb epc: chi hoi, ghe phan nganh, don gia nhap

Revision ID: c6f2a9d4e7b1
Revises: b7e3f9a2d4c6
Create Date: 2026-12-12 11:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c6f2a9d4e7b1"
down_revision: Union[str, Sequence[str], None] = "b7e3f9a2d4c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "epc_chapters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("area", sa.String(200), nullable=False),
        sa.Column("schedule", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "epc_seats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("vsic", sa.String(4), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("segment", sa.String(200), nullable=False),
        sa.Column("segment_key", sa.String(420), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("chapter_id", "kind", "vsic", "segment_key", name="uq_epc_seats"),
    )
    op.create_index("ix_epc_seats_chapter_id", "epc_seats", ["chapter_id"])
    op.create_index("ix_epc_seats_status", "epc_seats", ["status"])
    op.create_table(
        "epc_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("tier", sa.String(20), nullable=False),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("seat_id", sa.Integer(), sa.ForeignKey("epc_seats.id", ondelete="SET NULL"), nullable=True),
        sa.Column("industry", sa.String(300), nullable=False),
        sa.Column("founding", sa.Boolean(), nullable=False),
        sa.Column("company", sa.String(255), nullable=False),
        sa.Column("tax_code", sa.String(20), nullable=False),
        sa.Column("website", sa.String(255), nullable=False),
        sa.Column("address", sa.String(300), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("position", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("email", sa.String(150), nullable=False),
        sa.Column("referrer", sa.String(200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("public_note", sa.Text(), nullable=False),
        sa.Column("admin_note", sa.Text(), nullable=False),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("club_members.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ip", sa.String(64), nullable=False),
        sa.Column("email_sent_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_epc_applications_code", "epc_applications", ["code"], unique=True)
    for c in ("kind", "status", "tax_code", "phone", "email", "created_at"):
        op.create_index(f"ix_epc_applications_{c}", "epc_applications", [c])


def downgrade() -> None:
    op.drop_table("epc_applications")
    op.drop_table("epc_seats")
    op.drop_table("epc_chapters")
