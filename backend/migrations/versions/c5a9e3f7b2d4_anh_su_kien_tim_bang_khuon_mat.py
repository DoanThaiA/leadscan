"""anh su kien: thu vien anh, tim anh bang khuon mat, tai anh goc tru diem

Revision ID: c5a9e3f7b2d4
Revises: b7e2d9c4a1f6
Create Date: 2026-12-07 15:00:00.000000

events: photos_enabled, photo_price (điểm / ảnh, mặc định 1000), face_search_until, photo_categories.
event_photos / event_photo_faces (vector ArcFace 512 chiều — pgvector trên PostgreSQL) / photo_downloads / face_searches.
Tìm khuôn mặt lọc theo event_id rồi quét hết (mỗi sự kiện vài chục nghìn khuôn mặt) nên không tạo chỉ mục HNSW.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c5a9e3f7b2d4'
down_revision: Union[str, Sequence[str], None] = 'b7e2d9c4a1f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DIM = 512


def _vector_col(name: str, nullable: bool) -> sa.Column:
    if op.get_bind().dialect.name == "postgresql":
        from pgvector.sqlalchemy import VECTOR

        return sa.Column(name, VECTOR(DIM), nullable=nullable)
    return sa.Column(name, sa.JSON(), nullable=nullable)


def upgrade() -> None:
    with op.batch_alter_table("events", schema=None) as b:
        b.add_column(sa.Column("photos_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("photo_price", sa.Integer(), nullable=False, server_default="1000"))
        b.add_column(sa.Column("face_search_until", sa.Date(), nullable=True))
        b.add_column(sa.Column("photo_categories", sa.JSON(), nullable=False, server_default="[]"))

    op.create_table(
        "event_photos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(60), nullable=False, server_default=""),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("content_type", sa.String(40), nullable=False, server_default="image/jpeg"),
        sa.Column("original_key", sa.String(300), nullable=False),
        sa.Column("preview_key", sa.String(300), nullable=False, server_default=""),
        sa.Column("thumb_key", sa.String(300), nullable=False, server_default=""),
        sa.Column("width", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("height", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="uploading"),
        sa.Column("error", sa.String(300), nullable=False, server_default=""),
        sa.Column("face_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("event_id", "sha256", name="uq_event_photo_sha"),
    )
    op.create_index("ix_event_photos_event_id", "event_photos", ["event_id"])
    op.create_index("ix_event_photos_status", "event_photos", ["status"])

    op.create_table(
        "event_photo_faces",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("photo_id", sa.Integer(), sa.ForeignKey("event_photos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bbox", sa.JSON(), nullable=False),
        sa.Column("det_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("blur", sa.Float(), nullable=False, server_default="0"),
        sa.Column("size_px", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
        _vector_col("embedding", nullable=False),
    )
    op.create_index("ix_event_photo_faces_photo_id", "event_photo_faces", ["photo_id"])
    op.create_index("ix_event_photo_faces_event_id", "event_photo_faces", ["event_id"])

    op.create_table(
        "photo_downloads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("member_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("photo_id", sa.Integer(), sa.ForeignKey("event_photos.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("events.id", ondelete="SET NULL"), nullable=True),
        sa.Column("points", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("wallet_tx_id", sa.Integer(), sa.ForeignKey("wallet_transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_download_at", sa.DateTime(), nullable=False),
        sa.Column("downloads", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("company_id", "photo_id", name="uq_photo_download"),
    )
    op.create_index("ix_photo_downloads_company_id", "photo_downloads", ["company_id"])
    op.create_index("ix_photo_downloads_photo_id", "photo_downloads", ["photo_id"])
    op.create_index("ix_photo_downloads_event_id", "photo_downloads", ["event_id"])

    op.create_table(
        "face_searches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("member_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("matches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("det_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("ip", sa.String(64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        _vector_col("embedding", nullable=True),
    )
    op.create_index("ix_face_searches_event_id", "face_searches", ["event_id"])
    op.create_index("ix_face_searches_member_id", "face_searches", ["member_id"])
    op.create_index("ix_face_searches_created_at", "face_searches", ["created_at"])


def downgrade() -> None:
    op.drop_table("face_searches")
    op.drop_table("photo_downloads")
    op.drop_table("event_photo_faces")
    op.drop_table("event_photos")
    with op.batch_alter_table("events", schema=None) as b:
        b.drop_column("photo_categories")
        b.drop_column("face_search_until")
        b.drop_column("photo_price")
        b.drop_column("photos_enabled")
