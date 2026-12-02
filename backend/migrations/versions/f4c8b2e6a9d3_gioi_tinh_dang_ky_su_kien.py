"""dang ky su kien: them gioi tinh, dien cho cac dang ky dang co

Revision ID: f4c8b2e6a9d3
Revises: e2a7c5d9f4b1
Create Date: 2026-12-02 15:00:00.000000

event_registrations.gender: "male" / "female" / "" (chưa rõ). Dashboard check-in hiện ảnh chào nam / nữ theo cột này.

Điền sẵn cho các đăng ký sự kiện Business Matching CLB CEO1989 × Coolmate đang có — khớp theo MÃ ĐĂNG KÝ (duy nhất,
không phụ thuộc id của từng CSDL), chỉ ghi khi đăng ký chưa có giới tính. Giới tính đoán theo họ tên; 3 tên khó đoán
(đánh dấu "?") nên ban tổ chức xem lại ở trang Đăng ký sự kiện.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f4c8b2e6a9d3'
down_revision: Union[str, Sequence[str], None] = 'e2a7c5d9f4b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

M, F = "male", "female"
GENDERS = {
    "SKKAVDQT": M,  # Nguyễn Hồ Ân ?
    "SKTL64XG": F,  # Hạnh Nguyễn
    "SKV7UQQH": F,  # Lương Như Ý
    "SKLWRKGQ": M,  # Vu Duy Manh
    "SK4PNXW4": M,  # Nguyễn văn Thương
    "SKLPLJ6E": M,  # Nguyễn Công Thanh
    "SKXX9UDA": M,  # Đào Thành Công
    "SKPVWU6X": F,  # Hà Liên
    "SKXMP63G": F,  # Nguyễn Thị Ánh
    "SKAHWPK3": F,  # Dương Thị Thùy Hương
    "SKXVYWQP": M,  # Phạm Như Hải ?
    "SKU44DGP": F,  # Phạm Thị Oanh
    "SKJC3FXV": M,  # Lưu Hải Sơn
    "SKQHUAHM": F,  # Đào Thị Thùy Dương
    "SK77VNCT": F,  # Hoài Nghiêm ?
    "SKHWGUQR": F,  # Nguyễn Minh Phượng
    "SKFFP34L": F,  # Bùi Thị Mai Tuyết
    "SK36MTLX": F,  # Bùi Thanh Bích
    "SKXUPLXH": M,  # Lê Phú Thắng
    "SKEM6JEA": M,  # Vũ Hồng Quân
    "SKCRPGWF": F,  # Nguyen Hang
    "SKMYLYVM": M,  # Trần Quốc Toàn
    "SKJ7VAVJ": F,  # Phương Kim Cương (Vũ Thị Thanh Phương)
    "SKPQAGVM": M,  # Nguyễn Xuân Phúc
}


def upgrade() -> None:
    op.add_column("event_registrations", sa.Column("gender", sa.String(length=8), server_default="", nullable=False))
    t = sa.table("event_registrations", sa.column("code", sa.String), sa.column("gender", sa.String))
    for code, g in GENDERS.items():
        op.execute(t.update().where(t.c.code == code, t.c.gender == "").values(gender=g))


def downgrade() -> None:
    with op.batch_alter_table("event_registrations", schema=None) as batch_op:
        batch_op.drop_column("gender")
