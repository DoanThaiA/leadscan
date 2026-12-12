"""Lịch sinh hoạt và chứng từ tham dự của Chi hội EPC."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class EpcMeeting(Base):
    __tablename__ = "epc_meetings"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    kind: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12), default="published")
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)  # giờ Việt Nam
    ends_at: Mapped[datetime] = mapped_column(DateTime)
    venue: Mapped[str] = mapped_column(String(255), default="")
    agenda: Mapped[str] = mapped_column(Text, default="")
    host_id: Mapped[int | None] = mapped_column(ForeignKey("epc_accounts.id"))
    presentations: Mapped[str] = mapped_column(String(500), default="")
    checkin_key: Mapped[str] = mapped_column(String(48), unique=True)


class EpcAttendance(Base):
    __tablename__ = "epc_attendance"

    meeting_id: Mapped[int] = mapped_column(ForeignKey("epc_meetings.id"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    attendee: Mapped[str] = mapped_column(String(150))
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)  # UTC
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime)


class EpcMeetingGuest(Base):
    __tablename__ = "epc_meeting_guests"
    __table_args__ = (UniqueConstraint("meeting_id", "email", name="uq_epc_guest_per_meeting"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("epc_meetings.id"), index=True)
    inviter_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    company: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(150), index=True)
    industry: Mapped[str] = mapped_column(String(180))
    invitation_key: Mapped[str] = mapped_column(String(48), unique=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)


class EpcMeetingRequest(Base):
    __tablename__ = "epc_meeting_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # host, seasonal, special
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    decision: Mapped[str] = mapped_column(String(600), default="")
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
