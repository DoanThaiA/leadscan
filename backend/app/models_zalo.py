"""Tin nhắn thu thập từ Zalo → Claude (lịch chạy) đọc rồi tạo phiếu cơ hội NHÁP qua MCP quản trị.

ZaloMessage  1 tin nhắn Zalo (máy thu thập đẩy qua POST /api/webhooks/zalo bằng API key).

Chống trùng ở 3 lớp:
  1. Nhập liệu: dedupe_key (UNIQUE) = sha256 của (nguồn, nhóm, id tin) — hoặc (nhóm, người gửi, giờ gửi, nội dung) khi máy
     thu thập không có id tin. Đẩy lại cùng tin bao nhiêu lần cũng chỉ 1 dòng.
  2. Lấy ra xử lý: "claim" nguyên tử — mỗi tin chỉ giao cho 1 lượt chạy (status new → claimed, kèm claim_token). Hai lượt chạy
     chồng nhau không bao giờ nhận cùng 1 tin. Lượt chạy chết giữa chừng: claim hết hạn sau ZALO_CLAIM_LEASE_MIN phút → tin
     tự quay lại hàng đợi.
  3. Tạo phiếu: báo kết quả (complete) gắn tin ↔ phiếu (opportunity_id); nhiều tin cùng 1 nhu cầu gộp vào 1 phiếu.

Trạng thái (status):
  new      mới nhận, chờ xử lý
  claimed  đã giao cho 1 lượt chạy (claim_token, claimed_at); quá hạn lease thì coi như new
  done     đã tạo / gộp vào phiếu cơ hội (opportunity_id)
  skipped  không phải cơ hội (chào hàng, tán gẫu, thiếu thông tin…) — ghi lý do vào note
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow

ZALO_STATUSES = {
    "new": "Chờ xử lý",
    "claimed": "Đang xử lý",
    "done": "Đã tạo / gộp phiếu",
    "skipped": "Bỏ qua",
}


class ZaloMessage(Base):
    __tablename__ = "zalo_messages"
    __table_args__ = (
        # hàng đợi: lấy tin chờ xử lý theo thời điểm nhận
        Index("ix_zalo_messages_queue", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(64), unique=True)
    source: Mapped[str] = mapped_column(String(60), default="")  # tên máy thu thập / tài khoản Zalo
    msg_id: Mapped[str] = mapped_column(String(120), default="")  # id tin nhắn phía Zalo (nếu có)
    group_id: Mapped[str] = mapped_column(String(120), default="", index=True)
    group_name: Mapped[str] = mapped_column(String(300), default="")
    sender_id: Mapped[str] = mapped_column(String(120), default="")
    sender_name: Mapped[str] = mapped_column(String(200), default="")
    sender_phone: Mapped[str] = mapped_column(String(30), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    msg_type: Mapped[str] = mapped_column(String(30), default="text")  # text / image / file / link …
    attachments: Mapped[list] = mapped_column(JSON, default=list)  # [{name, url, type}]
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)  # giờ gửi trên Zalo (UTC)

    status: Mapped[str] = mapped_column(String(10), default="new")
    claim_token: Mapped[str] = mapped_column(String(40), default="", index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    note: Mapped[str] = mapped_column(String(500), default="")  # lý do bỏ qua / ghi chú khi gộp
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)  # giờ NHẬN vào hệ thống
