"""thu vien tai nguyen M6: su kien do pheu, ban tin tuan

Revision ID: b7e3f9a2d4c6
Revises: a6d2e8f4c9b1
"""

import sqlalchemy as sa
from alembic import op

revision = "b7e3f9a2d4c6"
down_revision = "a6d2e8f4c9b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=True),
        sa.Column("tool", sa.String(60), nullable=False, server_default=""),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("anon_id", sa.String(40), nullable=False, server_default=""),
        sa.Column("source", sa.String(80), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_resource_events_kind_time", "resource_events", ["kind", "created_at"])
    for col in ("resource_id", "user_id", "anon_id", "created_at"):
        op.create_index(f"ix_resource_events_{col}", "resource_events", [col])

    op.create_table(
        "newsletter_subscribers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("source", sa.String(60), nullable=False, server_default=""),
        sa.Column("token", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_newsletter_subscribers_status", "newsletter_subscribers", ["status"])

    op.create_table(
        "newsletter_issues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("week", sa.String(10), nullable=False, unique=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("intro", sa.Text(), nullable=False, server_default=""),
        sa.Column("blocks", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("sent_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("recipients", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_newsletter_issues_status", "newsletter_issues", ["status"])

    op.create_table(
        "newsletter_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("issue_id", sa.Integer(), sa.ForeignKey("newsletter_issues.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscriber_id", sa.Integer(), sa.ForeignKey("newsletter_subscribers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=True),  # trống = đang gửi (đã giữ chỗ)
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("issue_id", "subscriber_id"),
    )
    op.create_index("ix_newsletter_deliveries_issue_id", "newsletter_deliveries", ["issue_id"])


def downgrade() -> None:
    op.drop_table("newsletter_deliveries")
    op.drop_table("newsletter_issues")
    op.drop_table("newsletter_subscribers")
    op.drop_table("resource_events")
