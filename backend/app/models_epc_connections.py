"""Nhu cầu, cơ hội kinh doanh và buổi gặp 1-1 của hội viên EPC."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class EpcNeed(Base):
    __tablename__ = "epc_needs"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(180))
    industry: Mapped[str] = mapped_column(String(180), default="")
    description: Mapped[str] = mapped_column(Text)
    public_summary: Mapped[str] = mapped_column(String(600), default="", server_default="")
    public_approved: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcReferral(Base):
    __tablename__ = "epc_referrals"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(30))
    contact: Mapped[str] = mapped_column(String(450))
    description: Mapped[str] = mapped_column(Text)
    value: Mapped[int | None] = mapped_column(BigInteger)
    temperature: Mapped[str] = mapped_column(String(12))
    privacy: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(20), default="new")
    first_reply_at: Mapped[datetime | None] = mapped_column(DateTime)
    deadline_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    response: Mapped[str] = mapped_column(Text, default="")
    dispute: Mapped[str] = mapped_column(Text, default="")
    resolution: Mapped[str] = mapped_column(Text, default="")
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcOneToOne(Base):
    __tablename__ = "epc_one_to_one"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    proposer_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    duration: Mapped[int]
    format: Mapped[str] = mapped_column(String(12))
    place: Mapped[str] = mapped_column(String(350))
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(12), default="proposed")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
