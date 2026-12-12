"""Đào tạo, nhóm chuỗi giá trị và chương trình quốc tế EPC."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class EpcActivity(Base):
    __tablename__ = "epc_activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime)
    venue: Mapped[str] = mapped_column(String(200), default="")
    language: Mapped[str] = mapped_column(String(12), default="vi")
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("epc_international_partners.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcActivityMember(Base):
    __tablename__ = "epc_activity_members"

    activity_id: Mapped[int] = mapped_column(ForeignKey("epc_activities.id"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)


class EpcGroupMessage(Base):
    __tablename__ = "epc_group_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("epc_activities.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcInternationalPartner(Base):
    __tablename__ = "epc_international_partners"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    company: Mapped[str] = mapped_column(String(200))
    country: Mapped[str] = mapped_column(String(100))
    registration: Mapped[str] = mapped_column(String(250))
    representative: Mapped[str] = mapped_column(String(180))
    references: Mapped[str] = mapped_column(Text)
    screening: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
