"""Biểu quyết, ứng cử và hồ sơ giải trình EPC."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class EpcBallot(Base):
    __tablename__ = "epc_ballots"
    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON)
    eligible_ids: Mapped[list] = mapped_column(JSON, default=list)
    excluded_ids: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="draft")
    closes_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcBallotNomination(Base):
    __tablename__ = "epc_ballot_nominations"
    ballot_id: Mapped[int] = mapped_column(ForeignKey("epc_ballots.id"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), primary_key=True)
    statement: Mapped[str] = mapped_column(Text)


class EpcVote(Base):
    __tablename__ = "epc_votes"
    ballot_id: Mapped[int] = mapped_column(ForeignKey("epc_ballots.id"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), primary_key=True)
    choice: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcCase(Base):
    __tablename__ = "epc_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    notice: Mapped[str] = mapped_column(Text, default="")
    statement: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(Text, default="")
    appeal: Mapped[str] = mapped_column(Text, default="")
    final_decision: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20))
    reply_by: Mapped[datetime | None] = mapped_column(DateTime)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    final_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
