"""Mã OTP kích hoạt đối tác — nay là mã xác thực email của tài khoản (app/services/email_codes.py).

Giữ các hàm cũ cho API /api/partner/auth/otp/* : kích hoạt đối tác = xác thực email của tài khoản đăng nhập.
"""

from sqlalchemy.orm import Session

from app import accounts
from app.config import Settings
from app.models import PartnerUser
from app.services import email_codes
from app.services.email_codes import mask_email


def deliver(cfg: Settings, email: str, code: str, name: str = "") -> str:
    return email_codes.deliver(cfg, email, code, name)


def resend_after(db: Session, cfg: Settings, partner_id: int) -> int:
    p = db.get(PartnerUser, partner_id)
    return email_codes.resend_after(db, cfg, p.user_id) if p and p.user_id else 0


def send(db: Session, cfg: Settings, p: PartnerUser) -> dict:
    if p.email_verified_at:
        from fastapi import HTTPException

        raise HTTPException(409, "Email đã được xác thực.")
    if p.user.email_verified_at:  # email tài khoản đã xác thực (vd bằng Google) → kích hoạt luôn
        accounts.mark_email_verified(db, p.user, "Email tài khoản đã xác thực trước đó")
        db.commit()
        return {"sent": False, "verified": True}
    return email_codes.send_verify(db, cfg, p.user)


def verify(db: Session, cfg: Settings, p: PartnerUser, code: str) -> None:
    if p.email_verified_at:
        return
    email_codes.check_verify(db, cfg, p.user, code)
    accounts.mark_email_verified(db, p.user, f"Xác thực email {mask_email(p.email)} bằng mã OTP")
    db.commit()
