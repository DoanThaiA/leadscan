"""Dữ liệu vào/ra của hội viên CLB (cổng c89)."""

import base64
import binascii
from datetime import date

from pydantic import BaseModel, Field, field_validator

from app.schemas import Line, Out, UtcDatetime
from app.services.club_members import MAX_FILE_BYTES, norm_phone, normalize_epc_phone


class ClubMemberIn(BaseModel):
    stt: int | None = Field(None, ge=0, le=100000)
    full_name: Line = Field(min_length=2, max_length=150)
    birth_date: date | None = None
    phone: str = Field("", max_length=30)
    joined_on: date | None = None
    sponsor: Line = Field("", max_length=150)
    company: Line = Field("", max_length=255)
    gift_address: str = Field("", max_length=2000)
    website: Line = Field("", max_length=255)
    position: Line = Field("", max_length=200)
    industry: Line = Field("", max_length=200)
    fee_year: int | None = Field(None, ge=2000, le=2100)
    fee_amount: int | None = Field(None, ge=0, le=10_000_000_000)
    note: str = Field("", max_length=2000)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        if v.lstrip().startswith("+"):
            return normalize_epc_phone(v)
        p = norm_phone(v)
        if p and not (len(p) == 10 and p.startswith("0")):
            raise ValueError("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0.")
        return p

    @field_validator("gift_address", "note")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class ClubMemberOut(Out):
    id: int
    stt: int | None
    full_name: str
    birth_date: date | None
    phone: str
    joined_on: date | None
    sponsor: str
    company: str
    gift_address: str
    website: str
    position: str
    industry: str
    fee_year: int | None
    fee_amount: int | None
    note: str
    created_at: UtcDatetime
    updated_at: UtcDatetime


class ClubImportIn(BaseModel):
    file_name: str = Field(max_length=255)
    content: str  # base64 của file .xlsx
    dry_run: bool = True

    @field_validator("file_name")
    @classmethod
    def _xlsx(cls, v: str) -> str:
        if not v.lower().endswith(".xlsx"):
            raise ValueError("Chỉ nhận file Excel .xlsx.")
        return v

    def data(self) -> bytes:
        raw = self.content.split(",", 1)[1] if self.content.startswith("data:") else self.content
        if len(raw) > MAX_FILE_BYTES * 4 // 3 + 16:
            raise ValueError("File tối đa 5 MB.")
        try:
            return base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("File gửi lên không hợp lệ.") from None
