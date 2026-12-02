"""Tài khoản đăng nhập LeadScan — 1 người = 1 User, dùng cho mọi cổng (app/accounts.py).

User                1 email = 1 tài khoản: mật khẩu, xác thực email, khoá tài khoản
  ├─ UserIdentity   cách đăng nhập ngoài mật khẩu (Google…) — khoá theo (provider, subject), không theo email
  ├─ UserSession    phiên đăng nhập (cookie ls_session) — 1 phiên mở được mọi cổng mà tài khoản có hồ sơ
  ├─ UserCode       mã OTP xác thực email / token đặt lại mật khẩu (chỉ lưu hash)
  ├─ MemberUser     hồ sơ thành viên (gắn doanh nghiệp) — models.py, cột user_id
  └─ PartnerUser    hồ sơ đối tác — models.py, cột user_id

Hồ sơ chỉ giữ dữ liệu nghiệp vụ (doanh nghiệp, hạng, ví…) và trạng thái khoá riêng của cổng đó; mật khẩu, phiên,
xác thực email nằm ở User. Tài khoản chưa có hồ sơ nào vẫn đăng nhập được (vd vừa đăng ký / vào bằng Google) —
chọn vai trò ở /bat-dau.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow

USER_STATUSES = {"active": "Đang hoạt động", "locked": "Đã khoá"}
CODE_PURPOSES = {"verify_email": "Xác thực email", "reset_password": "Đặt lại mật khẩu"}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(150), unique=True)  # luôn chữ thường, đã trim
    full_name: Mapped[str] = mapped_column(String(100), default="")
    # None = chưa đặt mật khẩu (tạo bằng Google / webhook) → chỉ đăng nhập bằng Google hoặc "Quên mật khẩu"
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Dữ liệu cũ: hồ sơ thành viên & đối tác cùng email nhưng khác mật khẩu → nhận cả 2, lần đặt mật khẩu sau sẽ xoá
    legacy_password_hash: Mapped[str | None] = mapped_column(String(255))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    picture: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(12), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    # Hồ sơ (mỗi loại tối đa 1) — lazy="select": chỉ tải khi cần
    member: Mapped["MemberUser | None"] = relationship(back_populates="user", uselist=False)  # noqa: F821
    partner: Mapped["PartnerUser | None"] = relationship(back_populates="user", uselist=False)  # noqa: F821


class UserIdentity(Base):
    __tablename__ = "user_identities"
    __table_args__ = (UniqueConstraint("provider", "subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))  # "google"
    subject: Mapped[str] = mapped_column(String(64))  # "sub" của Google — không đổi kể cả khi đổi email
    email: Mapped[str] = mapped_column(String(150), default="")  # email phía nhà cung cấp lần gần nhất
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    user: Mapped[User] = relationship()


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")

    user: Mapped[User] = relationship(lazy="joined")


class UserCode(Base):
    """Mã 6 số xác thực email (purpose=verify_email) hoặc token dài đặt lại mật khẩu (purpose=reset_password)."""

    __tablename__ = "user_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str] = mapped_column(String(150), default="")  # email lúc gửi — đổi email thì mã cũ hết hiệu lực
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    provider: Mapped[str] = mapped_column(String(20), default="")  # "email" | "log" (máy dev chưa cấu hình mail)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)

    user: Mapped[User] = relationship()
