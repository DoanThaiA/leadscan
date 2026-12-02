"""Tài khoản LeadScan — 1 email = 1 User, 1 phiên đăng nhập cho mọi cổng (models_auth.py).

Mọi việc đăng ký / đăng nhập / mật khẩu / phiên / xác thực email đi qua module này:

  User  ──┬─ mật khẩu (password_hash; None = chưa đặt — vào bằng Google hoặc tạo qua webhook)
          ├─ email_verified_at (OTP qua email, Google, hoặc bấm link đặt lại mật khẩu)
          ├─ UserIdentity (Google) · UserSession (cookie ls_session) · UserCode (OTP / token đặt lại mật khẩu)
          ├─ MemberUser  hồ sơ thành viên (doanh nghiệp) — current_member (member_auth.py)
          └─ PartnerUser hồ sơ đối tác                   — current_partner / verified_partner (partner_auth.py)

Quy tắc:
- Tạo tài khoản / gắn hồ sơ: get_or_create_user() + attach_member() / attach_partner(). Hồ sơ luôn mang email của User.
- Đăng nhập: authenticate() (mật khẩu) hoặc routes/auth.py (Google) → open_session(). 1 phiên mở mọi cổng có hồ sơ;
  mỗi cổng vẫn tự kiểm hồ sơ của mình còn dùng được (member_usable / partner_usable).
- Email xác thực: mark_email_verified() — đồng thời kích hoạt hồ sơ đối tác (PartnerUser.email_verified_at).
- Mật khẩu: set_password() (đổi / đặt lại; tuỳ chọn đăng xuất mọi phiên khác).
- Chưa có hồ sơ nào → home_for() trả /bat-dau để chọn vai trò.
"""

import secrets
from datetime import timedelta

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models import MemberUser, PartnerEvent, PartnerUser
from app.models_auth import User, UserSession
from app.security import DUMMY_HASH, client_ip, sha256, verify_password

COOKIE = "ls_session"
COOKIE_PATH = "/api"
# Cookie phiên trước khi gộp tài khoản (đã chuyển sang user_sessions với cùng token_hash — migration c4d8e2f6a1b3):
# vẫn đọc được tới khi hết hạn, mở phiên mới / đăng xuất thì xoá.
LEGACY_COOKIES = (("ls_member", "/api"), ("ls_partner", "/api"), ("ls_pending", "/api"), ("ls_member", "/api/member"), ("ls_partner", "/api/partner"))

MEMBER_HOME = "/thanh-vien"
PARTNER_HOME = "/doi-tac/tong-quan"
PARTNER_VERIFY = "/xac-thuc-email"
ONBOARDING = "/bat-dau"
LOGIN_PAGE = "/dang-nhap"

MIN_PASSWORD = 8


def norm_email(email: str) -> str:
    return (email or "").strip().lower()


# ------------------------------------------------------------------ tra cứu


def user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == norm_email(email)))


def member_by_email(db: Session, email: str) -> MemberUser | None:
    return db.scalar(select(MemberUser).where(MemberUser.email == norm_email(email)))


def partner_by_email(db: Session, email: str) -> PartnerUser | None:
    return db.scalar(select(PartnerUser).where(PartnerUser.email == norm_email(email)))


def user_usable(u: User | None) -> bool:
    return bool(u and u.status == "active")


def member_usable(m: MemberUser | None) -> bool:
    return bool(m and m.is_active and m.company.status not in ("suspended", "rejected"))


def partner_usable(p: PartnerUser | None) -> bool:
    return bool(p and p.status == "active")


def portals_of(obj: User | MemberUser | PartnerUser) -> dict:
    """Tài khoản dùng được cổng nào (hiện nút chuyển cổng)."""
    u = obj if isinstance(obj, User) else obj.user
    if u is None:  # hồ sơ chưa gắn tài khoản (chỉ có trong dữ liệu test cũ)
        return {"member": isinstance(obj, MemberUser), "partner": isinstance(obj, PartnerUser)}
    return {"member": member_usable(u.member), "partner": partner_usable(u.partner)}


def home_for(u: User) -> str:
    """Trang nên vào sau khi đăng nhập. Chưa có hồ sơ → trang chủ (đã đăng nhập; Header mời "Hoàn tất hồ sơ" → /bat-dau)."""
    if member_usable(u.member):
        return MEMBER_HOME
    if partner_usable(u.partner):
        return PARTNER_HOME if u.partner.email_verified_at else PARTNER_VERIFY
    return "/"


def safe_next(v: str | None) -> str:
    """Chỉ nhận đường dẫn nội bộ (chống open redirect): /…, không //…, không /\\…"""
    v = (v or "").strip()
    if not v.startswith("/") or v.startswith("//") or v.startswith("/\\") or len(v) > 500 or any(c in v for c in "\r\n"):
        return ""
    return v


def next_or_home(u: User, next_path: str) -> str:
    """Quay lại trang đang xem nếu tài khoản vào được trang đó, không thì trang mặc định."""
    n = safe_next(next_path)
    if not n or n.startswith((LOGIN_PAGE, "/dang-ky", "/thanh-vien/dang-nhap", "/doi-tac/dang-nhap")):
        return home_for(u)
    if n.startswith("/thanh-vien") and not member_usable(u.member):
        return home_for(u) if u.member or u.partner else f"{ONBOARDING}?vai-tro=thanh-vien&next={n}"
    if n.startswith("/doi-tac/") and not partner_usable(u.partner):
        return home_for(u)
    return n


# ------------------------------------------------------------------ tạo tài khoản & gắn hồ sơ


def get_or_create_user(db: Session, email: str, full_name: str = "", password_hash: str | None = None) -> tuple[User, bool]:
    """Tài khoản của email (tạo nếu chưa có). Không đổi mật khẩu của tài khoản đã có."""
    email = norm_email(email)
    u = user_by_email(db, email)
    if u:
        if not u.full_name and full_name:
            u.full_name = full_name[:100]
        return u, False
    u = User(email=email, full_name=(full_name or email.split("@")[0])[:100], password_hash=password_hash)
    db.add(u)
    db.flush()
    return u, True


def attach_member(u: User, m: MemberUser) -> None:
    m.user = u
    m.email = u.email
    m.password_hash = ""


def attach_partner(u: User, p: PartnerUser) -> None:
    p.user = u
    p.email = u.email
    p.password_hash = ""
    if u.email_verified_at and not p.email_verified_at:
        p.email_verified_at = u.email_verified_at  # email đã xác thực → đối tác kích hoạt luôn


def mark_email_verified(db: Session, u: User, how: str, actor_id: int | None = None) -> None:
    """Xác thực email cho tài khoản + kích hoạt hồ sơ đối tác (nếu có). how: ghi nhật ký đối tác."""
    now = utcnow()
    if not u.email_verified_at:
        u.email_verified_at = now
    p = u.partner
    if p and not p.email_verified_at:
        p.email_verified_at = now
        db.add(PartnerEvent(partner_id=p.id, kind="email_verified", actor_id=actor_id, content=how[:500]))


# ------------------------------------------------------------------ mật khẩu


def has_password(u: User) -> bool:
    return bool(u.password_hash)


def check_password(u: User, password: str) -> bool:
    ok = bool(u.password_hash) and verify_password(password, u.password_hash)
    if not ok and u.legacy_password_hash:
        ok = verify_password(password, u.legacy_password_hash)
    return ok


def authenticate(db: Session, email: str, password: str) -> User | None:
    """Tài khoản nếu email + mật khẩu đúng (chưa xét khoá). Thời gian phản hồi như nhau khi email không tồn tại."""
    u = user_by_email(db, email)
    if not u or not u.password_hash:
        verify_password(password or "", DUMMY_HASH)
        return None
    return u if check_password(u, password) else None


def set_password(db: Session, u: User, pw_hash: str, *, end_sessions: bool, keep_token_hash: str | None = None) -> None:
    """Đặt mật khẩu mới (gộp luôn mật khẩu cũ khác nhau của dữ liệu trước khi gộp tài khoản).

    end_sessions: đăng xuất mọi phiên (trừ phiên keep_token_hash — phiên đang thao tác).
    """
    u.password_hash = pw_hash
    u.legacy_password_hash = None
    if end_sessions:
        stmt = delete(UserSession).where(UserSession.user_id == u.id)
        if keep_token_hash:
            stmt = stmt.where(UserSession.token_hash != keep_token_hash)
        db.execute(stmt)


# ------------------------------------------------------------------ phiên đăng nhập


def _tokens(request: Request) -> list[str]:
    out = [request.cookies.get(COOKIE, "")] + [request.cookies.get(name, "") for name, _ in LEGACY_COOKIES]
    return [t for t in dict.fromkeys(out) if t]


def current_session(request: Request, db: Session) -> UserSession | None:
    """Phiên còn hạn của request (cookie mới, hoặc cookie cũ trước khi gộp tài khoản)."""
    for token in _tokens(request):
        s = db.scalar(select(UserSession).where(UserSession.token_hash == sha256(token), UserSession.expires_at > utcnow()))
        if s:
            return s
    return None


def session_user(request: Request, db: Session) -> User | None:
    """Tài khoản đang đăng nhập (còn hoạt động) — None nếu chưa đăng nhập. Không kiểm Origin."""
    s = current_session(request, db)
    return s.user if s and user_usable(s.user) else None


def _clear_legacy(response: Response) -> None:
    for name, path in LEGACY_COOKIES:
        response.delete_cookie(name, path=path)


def open_session(db: Session, u: User, request: Request, response: Response) -> None:
    cfg = get_settings()
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=sha256(token), user_id=u.id, expires_at=utcnow() + timedelta(days=cfg.session_days),
                       ip=client_ip(request, cfg), user_agent=request.headers.get("user-agent", "")[:300]))
    u.last_login_at = utcnow()
    for prof in (u.member, u.partner):
        if prof is not None:
            prof.last_login_at = u.last_login_at
    db.commit()
    response.set_cookie(COOKIE, token, max_age=cfg.session_days * 86400, httponly=True, secure=cfg.cookie_secure, samesite="lax", path=COOKIE_PATH)
    _clear_legacy(response)


def logout(db: Session, request: Request, response: Response) -> None:
    tokens = _tokens(request)
    if tokens:
        db.execute(delete(UserSession).where(UserSession.token_hash.in_([sha256(t) for t in tokens])))
        db.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    _clear_legacy(response)


def end_sessions(db: Session, user_id: int) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))


# ------------------------------------------------------------------ dữ liệu trả về giao diện


def me_out(u: User) -> dict:
    """GET /api/auth/me — tài khoản + hồ sơ đang có + trang nên vào."""
    m, p = u.member, u.partner
    return {
        "user": {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "picture": u.picture,
            "email_verified": bool(u.email_verified_at),
            "has_password": has_password(u),
        },
        "member": {
            "company": m.company.name,
            "company_code": m.company.code,
            "active": member_usable(m),
        } if m else None,
        "partner": {
            "code": p.code,
            "verified": bool(p.email_verified_at),
            "active": partner_usable(p),
        } if p else None,
        "home": home_for(u),
    }
