"""anh su kien cong khai: tim bang selfie va tai anh goc khong can dang nhap, mien phi

Revision ID: d2b6f4a8c1e7
Revises: c5a9e3f7b2d4
Create Date: 2026-12-07 17:00:00.000000

face_searches.member_id cho phép NULL (khách không đăng nhập vẫn tìm được; chỉ ghi nhật ký, không lưu vector selfie).
event_photos.downloads: đếm lượt tải ảnh gốc (thay cho photo_downloads — không còn trừ điểm ví).
event_photos.face_status / face_error: nhận diện khuôn mặt tách khỏi trạng thái đăng ảnh (face-svc lỗi thì ảnh vẫn lên
thư viện). Dữ liệu cũ: ảnh "done" → đã nhận diện; sự kiện đang tắt thư viện → xoá vector khuôn mặt; vector selfie cũ → xoá.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd2b6f4a8c1e7'
down_revision: Union[str, Sequence[str], None] = 'c5a9e3f7b2d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('face_searches') as b:
        b.alter_column('member_id', existing_type=sa.Integer(), nullable=True)
    with op.batch_alter_table('event_photos') as b:
        b.add_column(sa.Column('downloads', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('face_status', sa.String(16), nullable=False, server_default='pending'))
        b.add_column(sa.Column('face_error', sa.String(300), nullable=False, server_default=''))
    op.execute("UPDATE event_photos SET face_status = 'done' WHERE status = 'done'")
    op.execute("DELETE FROM event_photo_faces WHERE event_id IN (SELECT id FROM events WHERE photos_enabled = false)")
    op.execute(
        "UPDATE event_photos SET face_status = 'off', face_count = 0, face_error = 'Thư viện ảnh đang tắt — chưa nhận diện khuôn mặt.' "
        "WHERE status = 'done' AND event_id IN (SELECT id FROM events WHERE photos_enabled = false)"
    )
    op.execute("UPDATE face_searches SET embedding = NULL")


def downgrade() -> None:
    with op.batch_alter_table('event_photos') as b:
        b.drop_column('face_error')
        b.drop_column('face_status')
        b.drop_column('downloads')
    op.execute("DELETE FROM face_searches WHERE member_id IS NULL")
    with op.batch_alter_table('face_searches') as b:
        b.alter_column('member_id', existing_type=sa.Integer(), nullable=False)
