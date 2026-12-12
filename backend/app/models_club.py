"""Hội viên câu lạc bộ của cổng sự kiện (hiện dùng cho CLB CEO 1989 — c89.leadscan.net).

Mỗi dòng = 1 hội viên, cột theo file "DANH SÁCH HỘI VIÊN CEO1989.xlsx" (nhập lại được bằng services/club_import.py).
Cột `site` để mỗi cổng có danh sách riêng; tài khoản cổng chỉ thấy hội viên cổng mình.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow

CLUB_SITES = ("c89", "epc")  # cổng có chức năng hội viên


class ClubMember(Base):
    __tablename__ = "club_members"

    id: Mapped[int] = mapped_column(primary_key=True)
    site: Mapped[str] = mapped_column(String(20), default="c89", server_default="c89", index=True)
    stt: Mapped[int | None] = mapped_column(Integer, nullable=True)  # số thứ tự trong danh sách của CLB

    full_name: Mapped[str] = mapped_column(String(150))
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    phone: Mapped[str] = mapped_column(String(20), default="", index=True)  # đã chuẩn hoá: 0xxxxxxxxx
    joined_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    sponsor: Mapped[str] = mapped_column(String(150), default="")  # người bảo trợ
    company: Mapped[str] = mapped_column(String(255), default="")  # tổ chức / công ty đang làm việc
    gift_address: Mapped[str] = mapped_column(Text, default="")  # địa chỉ giao hoa tặng sinh nhật
    website: Mapped[str] = mapped_column(String(255), default="")
    position: Mapped[str] = mapped_column(String(200), default="")  # vị trí / chức danh
    industry: Mapped[str] = mapped_column(String(200), default="")  # lĩnh vực ngành nghề
    fee_year: Mapped[int | None] = mapped_column(Integer, nullable=True)  # năm đóng phí gần nhất
    fee_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # số tiền (đ); trống = chưa đóng
    note: Mapped[str] = mapped_column(Text, default="")

    # chữ thường, bỏ dấu của các cột tìm kiếm — tìm "nguyen van" ra "Nguyễn Văn"
    search_text: Mapped[str] = mapped_column(Text, default="")

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
