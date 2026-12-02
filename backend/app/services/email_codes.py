"""Mã gửi qua email cho tài khoản (models_auth.UserCode): OTP 6 số xác thực email, token đặt lại mật khẩu.

- Xác thực email: send_verify() / verify_email() — giới hạn gửi lại (otp_resend_seconds), số mã/giờ (otp_max_per_hour),
  số lần nhập sai (otp_max_attempts), hiệu lực otp_ttl_minutes. Chỉ mã gửi gần nhất dùng được.
- Đặt lại mật khẩu: new_reset_token() / use_reset_token() — token dài trong link email, hiệu lực 60 phút
  (link tạo tài khoản qua webhook: registration_setup_days ngày).
Chỉ lưu sha256. Máy dev chưa cấu hình gửi mail → mã ghi vào log máy chủ.
"""

import logging
import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import utcnow
from app.models_auth import User, UserCode
from app.security import sha256

log = logging.getLogger(__name__)

VERIFY = "verify_email"
RESET = "reset_password"


def mask_email(email: str) -> str:
    """"nguyenvana@gmail.com" → "ng•••••••a@gmail.com"."""
    name, _, domain = email.partition("@")
    if len(name) <= 2:
        return name[:1] + "•" * max(0, len(name) - 1) + "@" + domain
    return name[:2] + "•" * (len(name) - 3) + name[-1] + "@" + domain


def _otp_hash(user_id: int, code: str) -> str:
    return sha256(f"{VERIFY}:{user_id}:{code}")


def deliver(cfg: Settings, email: str, code: str, name: str = "") -> str:
    """Gửi mã xác thực tới email; trả về kênh đã dùng ("email" hoặc "log")."""
    from app.services.notify import mail_provider, send_verify_code
    from app.worker import enqueue, send_verify_code_task

    if not mail_provider(cfg):
        log.warning("[OTP:log] Chưa cấu hình gửi email — mã xác thực %s: %s", email, code)
        return "log"
    if not enqueue(send_verify_code_task, email, name, code):
        send_verify_code(cfg, email, name, code)  # không có Redis → gửi ngay
    return "email"


def resend_after(db: Session, cfg: Settings, user_id: int) -> int:
    """Số giây còn phải chờ trước khi được gửi mã mới (0 = gửi được)."""
    last: datetime | None = db.scalar(select(func.max(UserCode.created_at)).where(UserCode.user_id == user_id, UserCode.purpose == VERIFY))
    if not last:
        return 0
    return max(0, cfg.otp_resend_seconds - int((utcnow() - last).total_seconds()))


def send_verify(db: Session, cfg: Settings, u: User) -> dict:
    if u.email_verified_at:
        raise HTTPException(409, "Email đã được xác thực.")
    wait = resend_after(db, cfg, u.id)
    if wait:
        raise HTTPException(429, f"Vui lòng chờ {wait} giây rồi gửi lại mã.")
    hour = db.scalar(select(func.count()).select_from(UserCode).where(
        UserCode.user_id == u.id, UserCode.purpose == VERIFY, UserCode.created_at > utcnow() - timedelta(hours=1)))
    if (hour or 0) >= cfg.otp_max_per_hour:
        raise HTTPException(429, "Bạn đã yêu cầu quá nhiều mã. Vui lòng thử lại sau 1 giờ hoặc liên hệ LeadScan.")
    code = f"{secrets.randbelow(10**6):06d}"
    provider = deliver(cfg, u.email, code, u.full_name)
    db.add(UserCode(user_id=u.id, purpose=VERIFY, code_hash=_otp_hash(u.id, code), email=u.email, provider=provider,
                    expires_at=utcnow() + timedelta(minutes=cfg.otp_ttl_minutes)))
    db.commit()
    return {"sent": True, "email": mask_email(u.email), "resend_after": cfg.otp_resend_seconds, "ttl_minutes": cfg.otp_ttl_minutes}


def check_verify(db: Session, cfg: Settings, u: User, code: str) -> None:
    """Kiểm mã xác thực email (raise 400 nếu sai / hết hạn). Đúng → đánh dấu mã đã dùng (chưa commit)."""
    c = db.scalar(select(UserCode).where(UserCode.user_id == u.id, UserCode.purpose == VERIFY, UserCode.used_at.is_(None))
                  .order_by(UserCode.created_at.desc(), UserCode.id.desc()).limit(1))
    if not c or c.expires_at < utcnow() or c.email != u.email:
        raise HTTPException(400, "Mã đã hết hạn. Vui lòng bấm gửi lại mã.")
    if c.attempts >= cfg.otp_max_attempts:
        raise HTTPException(400, "Bạn đã nhập sai quá nhiều lần. Vui lòng bấm gửi lại mã.")
    if not secrets.compare_digest(c.code_hash, _otp_hash(u.id, (code or "").strip())):
        c.attempts += 1
        db.commit()
        left = cfg.otp_max_attempts - c.attempts
        raise HTTPException(400, f"Mã xác thực không đúng. Còn {left} lần thử." if left else "Mã xác thực không đúng. Vui lòng bấm gửi lại mã.")
    c.used_at = utcnow()


def new_reset_token(db: Session, u: User, ttl: timedelta = timedelta(hours=1)) -> str:
    token = secrets.token_urlsafe(32)
    db.add(UserCode(user_id=u.id, purpose=RESET, code_hash=sha256(token), email=u.email, provider="email", expires_at=utcnow() + ttl))
    return token


def use_reset_token(db: Session, token: str) -> User | None:
    """Tài khoản của token đặt lại mật khẩu còn hiệu lực (đánh dấu đã dùng, chưa commit); None nếu sai / hết hạn."""
    if not token:
        return None
    c = db.scalar(select(UserCode).where(UserCode.code_hash == sha256(token), UserCode.purpose == RESET))
    if not c or c.used_at or c.expires_at < utcnow() or c.email != c.user.email:
        return None
    # dùng 1 token → các link đặt lại mật khẩu khác của tài khoản cũng hết hiệu lực
    db.execute(update(UserCode).where(UserCode.user_id == c.user_id, UserCode.purpose == RESET, UserCode.used_at.is_(None)).values(used_at=utcnow()))
    return c.user
