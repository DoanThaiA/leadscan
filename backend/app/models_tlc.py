"""Lớp đào tạo AI cho Tập đoàn TLC (tlc.leadscan.net): trang ghi danh của từng lớp + danh sách ghi danh.

TlcClass       1 lớp = 1 trang ghi danh (tlc.leadscan.net/<slug>). Toàn bộ chữ trên trang nằm trong `content` (JSON theo
               routes/tlc.ClassContent) và sửa được ở trang quản trị leadscan.net → Đào tạo → Lớp TLC.
               Chưa có lớp nào → tạo 2 lớp mặc định từ app/content/tlc_classes.json (thiết kế gốc).
TlcEnrollment  1 lượt ghi danh (họ tên + phòng ban). Lượt "Đã huỷ" trả lại ghế; các trạng thái khác giữ ghế.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow

TLC_ENROLL_STATUSES = {
    "registered": "Đã ghi danh",
    "confirmed": "Đã xác nhận",
    "attended": "Đã tham dự",
    "cancelled": "Đã huỷ",
}
TLC_FREE_STATUS = "cancelled"  # trạng thái không giữ ghế


class TlcClass(Base):
    __tablename__ = "tlc_classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True)  # đường dẫn trên tlc.leadscan.net
    sort: Mapped[int] = mapped_column(Integer, default=0)  # thứ tự; lớp đầu tiên hiện ở trang chủ tlc.leadscan.net
    capacity: Mapped[int] = mapped_column(Integer, default=30)  # tổng số ghế
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)  # tắt = đóng ghi danh (trang vẫn hiện)
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class TlcEnrollment(Base):
    __tablename__ = "tlc_enrollments"

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("tlc_classes.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="registered", index=True)
    full_name: Mapped[str] = mapped_column(String(100))
    department: Mapped[str] = mapped_column(String(150))
    note: Mapped[str] = mapped_column(Text, default="")  # ghi chú nội bộ
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    tlc_class = relationship("TlcClass", lazy="joined")
