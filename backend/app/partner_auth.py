"""Quyền vào cổng đối tác (/api/partner/*): đã đăng nhập (app/accounts.py) + có hồ sơ đối tác đang hoạt động.

Đối tác "kích hoạt" (gửi cơ hội, ví, rút tiền) = email tài khoản đã xác thực — PartnerUser.email_verified_at,
đồng bộ bởi accounts.mark_email_verified().
"""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import accounts
from app.config import get_settings
from app.db import get_db
from app.models import PartnerUser
from app.security import origin_allowed


def session_partner(request: Request, db: Session) -> PartnerUser | None:
    """Hồ sơ đối tác của tài khoản đang đăng nhập (đang hoạt động) — None nếu không có. Không kiểm Origin."""
    u = accounts.session_user(request, db)
    p = u.partner if u else None
    return p if accounts.partner_usable(p) else None


def end_all_sessions(db: Session, partner_id: int) -> None:
    """Đăng xuất mọi phiên của tài khoản đối tác (khoá / đổi thông tin nhận tiền)."""
    p = db.get(PartnerUser, partner_id)
    if p and p.user_id:
        accounts.end_sessions(db, p.user_id)


def current_partner(request: Request, db: Session = Depends(get_db)) -> PartnerUser:
    """Đối tác đã đăng nhập (kể cả chưa xác thực email — chỉ dùng cho các bước kích hoạt tài khoản)."""
    u = accounts.session_user(request, db)
    if not u:
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.")
    p = u.partner
    if not p:
        raise HTTPException(401, "Tài khoản chưa có hồ sơ đối tác.", headers={"X-Auth-Next": accounts.ONBOARDING})
    if not accounts.partner_usable(p):
        raise HTTPException(401, "Tài khoản đối tác đang bị khoá. Vui lòng liên hệ LeadScan.")  # như phiên hết hạn (bản cũ)
    if request.method not in ("GET", "HEAD", "OPTIONS") and not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")
    return p


def verified_partner(partner: PartnerUser = Depends(current_partner)) -> PartnerUser:
    """Đối tác đã kích hoạt (xác thực email) — điều kiện để gửi cơ hội, xem ví, rút tiền."""
    if not partner.email_verified_at:
        raise HTTPException(403, "Vui lòng xác thực email để kích hoạt tài khoản đối tác.")
    return partner
