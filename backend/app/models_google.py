"""Đăng nhập bằng Google (app/google_oauth.py, routes/google_auth.py).

GoogleAccount       1 tài khoản Google (khoá theo "sub" — không đổi kể cả khi người dùng đổi email Google)
  ├─ member_user    hồ sơ thành viên đã liên kết (cùng email đã xác thực, hoặc tạo từ bước "Hoàn tất hồ sơ")
  ├─ partner_user   hồ sơ đối tác đã liên kết (cùng email)
  └─ PendingSession phiên của tài khoản Google CHƯA có hồ sơ nào (cookie ls_pending): đã "đăng nhập" để duyệt web,
                    cần hoàn tất hồ sơ doanh nghiệp mới vào được cổng thành viên
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow
from app.models import MemberUser, PartnerUser


class GoogleAccount(Base):
    __tablename__ = "google_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    sub: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(150), index=True)  # email Google lần đăng nhập gần nhất (đã xác thực)
    full_name: Mapped[str] = mapped_column(String(100), default="")
    picture: Mapped[str] = mapped_column(String(500), default="")
    member_user_id: Mapped[int | None] = mapped_column(ForeignKey("member_users.id", ondelete="SET NULL"), unique=True)
    partner_user_id: Mapped[int | None] = mapped_column(ForeignKey("partner_users.id", ondelete="SET NULL"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    member_user: Mapped[MemberUser | None] = relationship()
    partner_user: Mapped[PartnerUser | None] = relationship()


class PendingSession(Base):
    __tablename__ = "google_pending_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    google_account_id: Mapped[int] = mapped_column(ForeignKey("google_accounts.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ip: Mapped[str] = mapped_column(String(64), default="")

    account: Mapped[GoogleAccount] = relationship(lazy="joined")
