"""Trang nội dung sửa được trên trang quản trị (không cần sửa code).

SitePage          nội dung đang hiện của 1 trang (vd "mo-hinh" = /gioi-thieu/mo-hinh), lưu dạng JSON theo schemas_pages.
                  Chưa có dòng = trang hiện nội dung mặc định (app/content/<key>.json).
SitePageRevision  bản trước mỗi lần lưu — để xem lại / khôi phục (giữ PAGE_REVISIONS_KEEP bản gần nhất mỗi trang).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow

PAGE_REVISIONS_KEEP = 30


class SitePage(Base):
    __tablename__ = "site_pages"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    content: Mapped[str] = mapped_column(Text)  # JSON (schemas_pages.PageDoc)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    updated_by = relationship("AdminUser", lazy="joined")


class SitePageRevision(Base):
    __tablename__ = "site_page_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_key: Mapped[str] = mapped_column(String(40), index=True)
    content: Mapped[str] = mapped_column(Text)  # nội dung TRƯỚC lần lưu này
    note: Mapped[str] = mapped_column(String(200), default="")  # ghi chú của người lưu
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    actor = relationship("AdminUser", lazy="joined")
