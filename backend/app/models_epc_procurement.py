"""Mua chung, combo và vốn xanh của EPC."""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class EpcProgram(Base):
    __tablename__ = "epc_programs"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))
    title: Mapped[str] = mapped_column(String(180))
    industry: Mapped[str] = mapped_column(String(150), default="")
    summary: Mapped[str] = mapped_column(Text)
    terms: Mapped[str] = mapped_column(Text)
    disclosure: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(String(40), default="")
    closes_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EpcQuote(Base):
    __tablename__ = "epc_quotes"
    __table_args__ = (UniqueConstraint("program_id", "supplier_key", name="uq_epc_program_supplier"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("epc_programs.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("epc_accounts.id"))
    supplier: Mapped[str] = mapped_column(String(180))
    supplier_key: Mapped[str] = mapped_column(String(180))
    price: Mapped[int] = mapped_column(BigInteger)
    offer: Mapped[str] = mapped_column(Text)
    commission: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(12), default="pending")


class EpcProgramCommitment(Base):
    __tablename__ = "epc_program_commitments"

    program_id: Mapped[int] = mapped_column(ForeignKey("epc_programs.id"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), primary_key=True)
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("epc_quotes.id"))
    quantity: Mapped[int]
    note: Mapped[str] = mapped_column(Text)
    agreed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime)


class EpcSolution(Base):
    __tablename__ = "epc_solutions"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("epc_accounts.id"), index=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("epc_chapters.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    industry: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    commission: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(12), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
