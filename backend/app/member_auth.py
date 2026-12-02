"""Quyền vào cổng thành viên (/api/member/*): đã đăng nhập (app/accounts.py) + có hồ sơ thành viên dùng được."""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import accounts
from app.config import get_settings
from app.db import get_db
from app.models import MemberUser
from app.security import origin_allowed


def session_member(request: Request, db: Session) -> MemberUser | None:
    """Hồ sơ thành viên của tài khoản đang đăng nhập (còn dùng được) — None nếu không có. Không kiểm Origin."""
    u = accounts.session_user(request, db)
    m = u.member if u else None
    return m if accounts.member_usable(m) else None


def current_member(request: Request, db: Session = Depends(get_db)) -> MemberUser:
    u = accounts.session_user(request, db)
    if not u:
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.")
    m = u.member
    if not m:
        # 401 kèm onboarding: giao diện đưa sang /bat-dau để tạo hồ sơ doanh nghiệp
        raise HTTPException(401, "Tài khoản chưa có hồ sơ thành viên doanh nghiệp.", headers={"X-Auth-Next": accounts.ONBOARDING})
    if not accounts.member_usable(m):
        raise HTTPException(401, "Tài khoản thành viên đang bị khoá. Vui lòng liên hệ LeadScan.")  # như phiên hết hạn (bản cũ)
    if request.method not in ("GET", "HEAD", "OPTIONS") and not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")
    return m
