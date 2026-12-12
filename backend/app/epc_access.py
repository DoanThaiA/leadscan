"""Xác thực hội viên EPC và tra cứu phạm vi Chi hội."""

import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import AdminUser
from app.models_epc import EpcApplication, EpcChapter
from app.models_epc_members import EpcAccessToken, EpcAccount, EpcStaffChapter
from app.security import origin_allowed, sha256

COOKIE = "epc_session"
COOKIE_PATH = "/api/epc/member"


def check_origin(request: Request) -> None:
    if request.method not in ("GET", "HEAD", "OPTIONS") and not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")


def new_token(db: Session, account_id: int, purpose: str, lifetime: timedelta) -> str:
    now = utcnow()
    token = secrets.token_urlsafe(32)
    db.execute(delete(EpcAccessToken).where(EpcAccessToken.account_id == account_id, EpcAccessToken.expires_at <= now))
    db.add(EpcAccessToken(token_hash=sha256(token), account_id=account_id, purpose=purpose, expires_at=now + lifetime))
    return token


def open_session(db: Session, account: EpcAccount, request: Request, response: Response) -> None:
    cfg = get_settings()
    if old := request.cookies.get(COOKIE):
        db.execute(delete(EpcAccessToken).where(EpcAccessToken.token_hash == sha256(old), EpcAccessToken.purpose == "session"))
    token = new_token(db, account.id, "session", timedelta(days=cfg.session_days))
    db.commit()
    response.set_cookie(COOKIE, token, path=COOKIE_PATH, httponly=True, secure=cfg.cookie_secure, samesite="lax",
                        max_age=cfg.session_days * 86400)


def current_account(request: Request, response: Response, db: Session = Depends(get_db)) -> EpcAccount:
    check_origin(request)
    token = request.cookies.get(COOKIE)
    account = db.scalar(
        select(EpcAccount).join(EpcAccessToken, EpcAccessToken.account_id == EpcAccount.id).where(
            EpcAccessToken.token_hash == sha256(token), EpcAccessToken.purpose == "session", EpcAccessToken.expires_at > utcnow(),
            EpcAccount.is_active.is_(True), EpcAccount.activated_at.is_not(None),
        )
    ) if token else None
    if not account:
        raise HTTPException(401, "Phiên đăng nhập EPC đã hết hạn.")
    response.headers["Cache-Control"] = "private, no-store"
    return account


def member_chapters(member_id: int):
    return select(EpcApplication.chapter_id).where(
        EpcApplication.member_id == member_id, EpcApplication.kind == "member", EpcApplication.status == "approved",
        EpcApplication.chapter_id.is_not(None),
    ).distinct()


def staff_chapters(db: Session, user: AdminUser) -> set[int] | None:
    if user.role == "admin" and user.site in (None, "epc"):
        return None
    return set(db.scalars(select(EpcStaffChapter.chapter_id).where(EpcStaffChapter.user_id == user.id)))


def require_chapter(db: Session, user: AdminUser, chapter_id: int | None) -> None:
    chapters = staff_chapters(db, user)
    if chapters is not None and chapter_id not in chapters:
        raise HTTPException(404, "Không tìm thấy hồ sơ trong Chi hội được phân công.")


def chapter_options(db: Session, user: AdminUser) -> list[dict]:
    allowed = staff_chapters(db, user)
    stmt = select(EpcChapter.id, EpcChapter.name).order_by(EpcChapter.sort_order, EpcChapter.id)
    if allowed is not None:
        stmt = stmt.where(EpcChapter.id.in_(allowed))
    return [{"id": cid, "name": name} for cid, name in db.execute(stmt)]


def account_from_application(db: Session, application: EpcApplication) -> tuple[EpcAccount, bool]:
    existing = db.scalar(select(EpcAccount).where(EpcAccount.member_id == application.member_id))
    if existing:
        if existing.email != application.email:
            raise HTTPException(409, "Hội viên đã có tài khoản EPC sử dụng email khác. Hãy kiểm tra email đăng nhập trước khi duyệt.")
        if not existing.is_active:
            existing.is_active = True
            existing.activated_at = None
            existing.password_hash = None
            return existing, True
        return existing, False
    if db.scalar(select(EpcAccount.id).where(EpcAccount.email == application.email)):
        raise HTTPException(409, "Email này đã được một hội viên EPC khác sử dụng.")
    account = EpcAccount(member_id=application.member_id, email=application.email)
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Hồ sơ đã được xử lý đồng thời. Hãy tải lại và kiểm tra tài khoản EPC.") from None
    return account, True
