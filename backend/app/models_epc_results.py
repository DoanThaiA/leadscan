"""Kết quả đã kiểm chứng, bảng điểm và tài liệu bảo mật EPC."""

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class EpcResult(Base):
    __tablename__ = "epc_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    referral_id: Mapped[int | None] = mapped_column(ForeignKey("epc_referrals.id"))
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(180))
    value: Mapped[int] = mapped_column(BigInteger)
    happened_on: Mapped[date] = mapped_column(Date)
    evidence: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(18), default="pending")
    public_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    story: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(Text, default="")
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcScore(Base):
    __tablename__ = "epc_scores"
    __table_args__ = (UniqueConstraint("chapter_id", "account_id", "period", name="uq_epc_member_period_score"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    period: Mapped[str] = mapped_column(String(7))
    score: Mapped[int]
    components: Mapped[dict] = mapped_column(JSON)
    closed_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    closed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcDocument(Base):
    __tablename__ = "epc_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    content: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(String(40))
    privacy: Mapped[str] = mapped_column(String(12))
    terms: Mapped[str] = mapped_column(Text, default="")
    allowed_ids: Mapped[list] = mapped_column(JSON, default=list)
    referral_id: Mapped[int | None] = mapped_column(ForeignKey("epc_referrals.id"), unique=True)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcDocumentAccess(Base):
    __tablename__ = "epc_document_access"

    document_id: Mapped[int] = mapped_column(ForeignKey("epc_documents.id"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), primary_key=True)
    signed_as: Mapped[str] = mapped_column(String(150), default="")
    signed_at: Mapped[datetime | None] = mapped_column(DateTime)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime)
