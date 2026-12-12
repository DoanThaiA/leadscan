"""Lập lịch, khách mời, điểm danh và tạm hoãn EPC.

Revision ID: a2d8c5f1b6e4
Revises: f1c7e4b9a3d2
"""

import sqlalchemy as sa
from alembic import op

revision = "a2d8c5f1b6e4"
down_revision = "f1c7e4b9a3d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "epc_meetings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("venue", sa.String(255), nullable=False),
        sa.Column("agenda", sa.Text(), nullable=False),
        sa.Column("host_id", sa.Integer(), sa.ForeignKey("epc_accounts.id")),
        sa.Column("presentations", sa.String(500), nullable=False),
        sa.Column("checkin_key", sa.String(48), nullable=False, unique=True),
    )
    op.create_index("ix_epc_meetings_chapter_id", "epc_meetings", ["chapter_id"])
    op.create_index("ix_epc_meetings_starts_at", "epc_meetings", ["starts_at"])
    op.create_table(
        "epc_attendance",
        sa.Column("meeting_id", sa.Integer(), sa.ForeignKey("epc_meetings.id"), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), primary_key=True),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("attendee", sa.String(150), nullable=False),
        sa.Column("checked_in_at", sa.DateTime()),
        sa.Column("checked_out_at", sa.DateTime()),
    )
    op.create_table(
        "epc_meeting_guests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("meeting_id", sa.Integer(), sa.ForeignKey("epc_meetings.id"), nullable=False),
        sa.Column("inviter_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("company", sa.String(255), nullable=False),
        sa.Column("email", sa.String(150), nullable=False),
        sa.Column("industry", sa.String(180), nullable=False),
        sa.Column("invitation_key", sa.String(48), nullable=False, unique=True),
        sa.Column("confirmed_at", sa.DateTime()),
        sa.Column("checked_in_at", sa.DateTime()),
        sa.UniqueConstraint("meeting_id", "email", name="uq_epc_guest_per_meeting"),
    )
    for column in ("meeting_id", "inviter_id", "email"):
        op.create_index(f"ix_epc_meeting_guests_{column}", "epc_meeting_guests", [column])
    op.create_table(
        "epc_meeting_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("epc_chapters.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("epc_accounts.id"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("decision", sa.String(600), nullable=False),
        sa.Column("decided_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL")),
        sa.Column("decided_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for column in ("chapter_id", "account_id"):
        op.create_index(f"ix_epc_meeting_requests_{column}", "epc_meeting_requests", [column])


def downgrade() -> None:
    for table in ("epc_meeting_requests", "epc_meeting_guests", "epc_attendance", "epc_meetings"):
        op.drop_table(table)
