"""Website CLB EPC (epc.leadscan.net): Chi hội, ghế phân ngành, đơn gia nhập / đăng ký dự thử.

Nội dung chữ và biểu phí (EpcContent trong schemas_epc) lưu ở site_pages, key = EPC_PAGE_KEY.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow

EPC_PAGE_KEY = "epc"
REVIEW_DAYS = 30  # từ nộp đơn đến kết nạp
GUEST_MAX = 2  # số phiên dự thử tối đa với tư cách khách mời

TIERS = {"factory": "Hội viên Nhà máy", "partner": "Hội viên Đối tác giải pháp", "international": "Hội viên Quốc tế"}
APP_STATUSES = {
    "new": "Đã nhận", "reviewing": "Đang xét duyệt", "need_info": "Cần bổ sung",
    "approved": "Đã duyệt", "rejected": "Chưa phù hợp", "withdrawn": "Đã rút đơn",
    "ended": "Đã kết thúc tư cách hội viên",
}
APP_CLOSED = ("approved", "rejected", "withdrawn", "ended")


class EpcChapter(Base):
    __tablename__ = "epc_chapters"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    area: Mapped[str] = mapped_column(String(200), default="")  # địa bàn
    schedule: Mapped[str] = mapped_column(String(300), default="")  # lịch họp cố định
    description: Mapped[str] = mapped_column(Text, default="")
    is_public: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcSeat(Base):
    """1 ghế = 1 phân ngành (VSIC cấp 4 + phân khúc) hoặc 1 nhóm giải pháp trong 1 Chi hội."""

    __tablename__ = "epc_seats"
    __table_args__ = (UniqueConstraint("chapter_id", "kind", "vsic", "segment_key", name="uq_epc_seats"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="factory")  # factory | partner
    vsic: Mapped[str] = mapped_column(String(4), default="")  # ghế đối tác giải pháp có thể để trống
    name: Mapped[str] = mapped_column(String(200))  # tên ngành / nhóm giải pháp
    segment: Mapped[str] = mapped_column(String(200), default="")  # phân khúc
    # bỏ dấu, chống tạo trùng ghế. Ghế Nhà máy: chỉ phân khúc (ngành đã định danh bằng VSIC); đối tác: tên + phân khúc
    segment_key: Mapped[str] = mapped_column(String(420), default="")
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open | held | taken
    application_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # đơn đang giữ / đã nhận ghế
    note: Mapped[str] = mapped_column(String(500), default="")  # nội bộ, không hiện công khai
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    chapter = relationship(EpcChapter, lazy="joined")


class EpcApplication(Base):
    __tablename__ = "epc_applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(10), default="member", index=True)  # member = đơn hội viên, guest = dự thử
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)

    tier: Mapped[str] = mapped_column(String(20), default="")
    chapter_id: Mapped[int | None] = mapped_column(ForeignKey("epc_chapters.id", ondelete="SET NULL"), nullable=True)
    seat_id: Mapped[int | None] = mapped_column(ForeignKey("epc_seats.id", ondelete="SET NULL"), nullable=True)
    industry: Mapped[str] = mapped_column(String(300), default="")  # phân ngành khách tự mô tả
    founding: Mapped[bool] = mapped_column(Boolean, default=False)  # muốn xét suất sáng lập
    waiting_for_seat: Mapped[bool] = mapped_column(Boolean, default=False)
    review_started_at: Mapped[datetime | None] = mapped_column(DateTime)
    international_partner_id: Mapped[int | None] = mapped_column(ForeignKey("epc_international_partners.id"))
    guest_event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), index=True)
    guest_event_title: Mapped[str] = mapped_column(String(200), default="", server_default="")

    company: Mapped[str] = mapped_column(String(255))
    tax_code: Mapped[str] = mapped_column(String(20), default="", index=True)
    website: Mapped[str] = mapped_column(String(255), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    full_name: Mapped[str] = mapped_column(String(150))
    position: Mapped[str] = mapped_column(String(150), default="")
    phone: Mapped[str] = mapped_column(String(20), index=True)  # đã chuẩn hoá 0xxxxxxxxx
    email: Mapped[str] = mapped_column(String(150), index=True)
    referrer: Mapped[str] = mapped_column(String(200), default="")  # hội viên giới thiệu / đơn vị đề cử
    message: Mapped[str] = mapped_column(Text, default="")

    public_note: Mapped[str] = mapped_column(Text, default="")  # khách thấy khi tra cứu đơn
    admin_note: Mapped[str] = mapped_column(Text, default="")
    member_id: Mapped[int | None] = mapped_column(ForeignKey("club_members.id", ondelete="SET NULL"), nullable=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    receipt_sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    notice_sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    chapter = relationship(EpcChapter, lazy="joined")
    seat = relationship(EpcSeat, lazy="joined")
