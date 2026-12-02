"""Tài khoản LeadScan dùng chung mọi cổng: /api/auth/* và /api/onboarding/* (lõi ở app/accounts.py).

Luồng chuẩn (giao diện: /dang-ky, /dang-nhap, /xac-thuc-email, /quen-mat-khau, /dat-lai-mat-khau, /bat-dau):

  Đăng ký  POST /api/auth/register (họ tên, email, mật khẩu) ─┐
  Google   GET  /api/auth/google/start → Google → callback ───┼─→ đã đăng nhập (1 phiên cho mọi cổng)
  Đăng nhập POST /api/auth/login (email, mật khẩu) ───────────┘
           │ email chưa xác thực → POST /api/auth/verify-email (mã OTP 6 số gửi qua email)
           │ chưa có hồ sơ → /bat-dau chọn vai trò:
           │     POST /api/onboarding/member   (thông tin doanh nghiệp — cần email đã xác thực)
           │     POST /api/onboarding/partner  (thông tin đối tác — kích hoạt khi email đã xác thực)
           └→ cổng thành viên /thanh-vien, cổng đối tác /doi-tac (GET /api/auth/me cho biết nên vào đâu)

API cũ /api/member/auth/*, /api/partner/auth/*, /api/registrations vẫn chạy (gọi cùng lõi) để không gãy giao diện cũ.
"""

import logging
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounts, google_oauth
from app.config import get_settings
from app.db import get_db, utcnow
from app.google_oauth import GoogleError
from app.models import PARTNER_KINDS, PartnerEvent, PartnerUser
from app.models_auth import User, UserIdentity
from app.registration_form import _EMAIL, clean1, normalize
from app.security import add_hit, client_ip, hash_password, origin_allowed, rate_limited, sha256
from app.services import email_codes
from app.worker import enqueue, enqueue_new_registration, send_password_reset_task

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
NO_STORE = {"Cache-Control": "no-store"}


def _fail(status: int, message: str, fields: dict | None = None, headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"detail": message, "fields": fields or {}}, status_code=status, headers={**NO_STORE, **(headers or {})})


def _out(u: User | None, **extra) -> dict:
    base = accounts.me_out(u) if u else {"user": None, "member": None, "partner": None, "home": "/"}
    return {**base, "google": google_oauth.enabled(), **extra}


def _origin(request: Request) -> None:
    if not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")


def _user(request: Request, db: Session) -> User:
    u = accounts.session_user(request, db)
    if not u:
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.")
    return u


def _all_profiles_locked(u: User) -> bool:
    """Có hồ sơ nhưng không hồ sơ nào dùng được (bị khoá ở mọi cổng)."""
    return bool(u.member or u.partner) and not (accounts.member_usable(u.member) or accounts.partner_usable(u.partner))


# ================================================================== trạng thái


@router.get("/auth/me")
def me(request: Request, db: Session = Depends(get_db)):
    """Ai đang đăng nhập + hồ sơ đang có + trang nên vào. Chưa đăng nhập: user = null (không trả 401)."""
    return JSONResponse(_out(accounts.session_user(request, db)), headers=NO_STORE)


# ================================================================== đăng ký / đăng nhập bằng email


@router.post("/auth/register", status_code=201)
def register(request: Request, response: Response, raw: dict | None = Body(None), db: Session = Depends(get_db)):
    """Tạo tài khoản (chưa có hồ sơ) → đăng nhập luôn + gửi mã xác thực email."""
    cfg = get_settings()
    _origin(request)
    if not isinstance(raw, dict) or str(raw.get("website_url") or "").strip():  # honeypot: bot điền ô ẩn
        return _fail(400, "Dữ liệu gửi lên không hợp lệ.")
    try:
        elapsed = int(raw.get("elapsed_ms") or 0)
    except (TypeError, ValueError):
        elapsed = 0
    if elapsed < cfg.min_fill_ms:
        return _fail(429, "Bạn thao tác quá nhanh, vui lòng thử lại.")
    full_name = clean1(raw.get("full_name"), 100)
    email = accounts.norm_email(clean1(raw.get("email"), 150))
    password = raw.get("password") if isinstance(raw.get("password"), str) else ""
    errors: dict[str, str] = {}
    if len(full_name) < 2:
        errors["full_name"] = "Vui lòng nhập họ và tên."
    if not _EMAIL.match(email):
        errors["email"] = "Email chưa đúng định dạng."
    if not accounts.MIN_PASSWORD <= len(password) <= 200:
        errors["password"] = f"Mật khẩu cần ít nhất {accounts.MIN_PASSWORD} ký tự."
    if raw.get("agree") is not True:
        errors["agree"] = "Bạn cần đồng ý Điều khoản sử dụng và Chính sách bảo mật."
    if errors:
        return _fail(422, "Vui lòng kiểm tra lại thông tin.", errors)

    rl_key = "signup:" + sha256(client_ip(request, cfg))
    if rate_limited(db, rl_key, cfg.rate_limit_per_hour, timedelta(hours=1)):
        return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút.")
    if accounts.user_by_email(db, email):
        return _fail(409, "Email này đã có tài khoản LeadScan. Vui lòng đăng nhập (hoặc bấm Quên mật khẩu).",
                     {"email": "Email đã có tài khoản — vui lòng đăng nhập."})
    u, _ = accounts.get_or_create_user(db, email, full_name, hash_password(password))
    add_hit(db, rl_key)
    db.commit()
    accounts.open_session(db, u, request, response)
    try:
        sent = email_codes.send_verify(db, cfg, u)
    except HTTPException:
        sent = {"sent": False}
    return _out(u, otp=sent)


class LoginIn(BaseModel):
    email: str = Field(max_length=150)
    password: str = Field(max_length=200)
    next: str = Field("", max_length=500)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    cfg = get_settings()
    _origin(request)
    key = "login:" + sha256(client_ip(request, cfg))
    if rate_limited(db, key, cfg.login_attempts_per_15min, timedelta(minutes=15)):
        raise HTTPException(429, "Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau 15 phút.")
    u = accounts.authenticate(db, body.email, body.password)
    if not u:
        add_hit(db, key)
        db.commit()
        hint = accounts.user_by_email(db, body.email)
        if hint and not accounts.has_password(hint):
            raise HTTPException(401, "Tài khoản này chưa đặt mật khẩu. Vui lòng bấm \"Tiếp tục với Google\" hoặc \"Quên mật khẩu\".")
        raise HTTPException(401, "Email hoặc mật khẩu không đúng.")
    if not accounts.user_usable(u) or _all_profiles_locked(u):
        raise HTTPException(403, "Tài khoản đang bị khoá. Vui lòng liên hệ LeadScan.")
    accounts.open_session(db, u, request, response)
    return _out(u, redirect=accounts.next_or_home(u, body.next))


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    accounts.logout(db, request, response)


# ================================================================== xác thực email


@router.post("/auth/verify-email/send")
def verify_send(request: Request, db: Session = Depends(get_db)):
    cfg = get_settings()
    _origin(request)
    u = _user(request, db)
    key = "otp:" + sha256(client_ip(request, cfg))
    if rate_limited(db, key, 20, timedelta(hours=1)):
        raise HTTPException(429, "Bạn đã yêu cầu quá nhiều mã. Vui lòng thử lại sau.")
    add_hit(db, key)
    return email_codes.send_verify(db, cfg, u)


@router.get("/auth/verify-email")
def verify_status(request: Request, db: Session = Depends(get_db)):
    """Trạng thái màn hình nhập mã: email (che bớt), đã xác thực chưa, còn bao lâu mới gửi lại được."""
    u = _user(request, db)
    return {"email": email_codes.mask_email(u.email), "verified": bool(u.email_verified_at),
            "resend_after": 0 if u.email_verified_at else email_codes.resend_after(db, get_settings(), u.id)}


class CodeIn(BaseModel):
    code: str = Field(min_length=4, max_length=10)


@router.post("/auth/verify-email")
def verify_email(body: CodeIn, request: Request, db: Session = Depends(get_db)):
    _origin(request)
    u = _user(request, db)
    if not u.email_verified_at:
        email_codes.check_verify(db, get_settings(), u, body.code)
        accounts.mark_email_verified(db, u, f"Xác thực email {email_codes.mask_email(u.email)} bằng mã OTP")
        db.commit()
    return _out(u)


# ================================================================== mật khẩu


class ForgotIn(BaseModel):
    email: str = Field(max_length=150)


@router.post("/auth/forgot")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Luôn trả cùng một thông báo để không lộ email nào có tài khoản."""
    cfg = get_settings()
    key = "forgot:" + sha256(client_ip(request, cfg))
    if rate_limited(db, key, 5, timedelta(hours=1)):
        raise HTTPException(429, "Bạn đã yêu cầu quá nhiều lần. Vui lòng thử lại sau.")
    add_hit(db, key)
    u = accounts.user_by_email(db, body.email)
    if u and accounts.user_usable(u):
        token = email_codes.new_reset_token(db, u)
        db.commit()
        enqueue(send_password_reset_task, u.email, u.full_name, token)
    db.commit()
    return {"ok": True, "message": "Nếu email có tài khoản, chúng tôi đã gửi liên kết đặt lại mật khẩu (hiệu lực 60 phút)."}


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(min_length=accounts.MIN_PASSWORD, max_length=200)


@router.post("/auth/reset")
def reset(body: ResetIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Đặt mật khẩu mới từ link email → đăng xuất mọi phiên cũ, đăng nhập luôn ở trình duyệt này."""
    u = email_codes.use_reset_token(db, body.token)
    if not u:
        raise HTTPException(400, "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.")
    accounts.set_password(db, u, hash_password(body.password), end_sessions=True)
    accounts.mark_email_verified(db, u, "Xác thực email qua link đặt lại mật khẩu")  # mở được link = có hộp thư
    if u.partner:
        db.add(PartnerEvent(partner_id=u.partner.id, kind="password", content="Đặt lại mật khẩu qua email"))
    db.commit()
    if not accounts.user_usable(u) or _all_profiles_locked(u):
        return _out(None, redirect=accounts.LOGIN_PAGE)
    accounts.open_session(db, u, request, response)
    return _out(u, redirect=accounts.home_for(u))


class PasswordIn(BaseModel):
    current_password: str = Field("", max_length=200)
    new_password: str = Field(min_length=accounts.MIN_PASSWORD, max_length=200)


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordIn, request: Request, db: Session = Depends(get_db)):
    """Đổi mật khẩu (chưa có mật khẩu — vào bằng Google — thì đặt lần đầu, không hỏi mật khẩu cũ).

    Đăng xuất mọi phiên khác, giữ phiên đang dùng."""
    _origin(request)
    u = _user(request, db)
    if accounts.has_password(u) and not accounts.check_password(u, body.current_password):
        raise HTTPException(400, "Mật khẩu hiện tại không đúng.")
    s = accounts.current_session(request, db)
    accounts.set_password(db, u, hash_password(body.new_password), end_sessions=True, keep_token_hash=s.token_hash if s else None)
    if u.partner:
        db.add(PartnerEvent(partner_id=u.partner.id, kind="password", content="Đổi mật khẩu"))
    db.commit()


# ================================================================== Google


def _login_error(code: str) -> RedirectResponse:
    resp = RedirectResponse(f"{accounts.LOGIN_PAGE}?loi={code}", status_code=303, headers=NO_STORE)
    google_oauth.clear_flow(resp)
    return resp


def _google_start(request: Request, next: str):
    if not google_oauth.enabled():
        return _login_error("google-tat")
    resp = RedirectResponse("/", status_code=303, headers=NO_STORE)
    resp.headers["location"] = google_oauth.start(request, resp, next)
    return resp


def _google_callback(request: Request, code: str, state: str, error: str, db: Session):
    cfg = get_settings()
    if not google_oauth.enabled():
        return _login_error("google-tat")
    if error:  # người dùng bấm Huỷ ở trang Google (access_denied) hoặc Google báo lỗi
        return _login_error("google-huy" if error == "access_denied" else "google")
    key = "glogin:" + sha256(client_ip(request, cfg))
    if rate_limited(db, key, cfg.login_attempts_per_15min * 3, timedelta(minutes=15)):
        return _login_error("nhieu-lan")
    add_hit(db, key)
    db.commit()
    try:
        flow = google_oauth.read_flow(request)
        if not state or state != flow["s"] or not code:
            raise GoogleError("google-het-han", "state không khớp")
        info = google_oauth.exchange(request, code, flow)
    except GoogleError as e:
        log.warning("Đăng nhập Google lỗi: %s", e)
        return _login_error(e.code)

    now = utcnow()
    ident = db.scalar(select(UserIdentity).where(UserIdentity.provider == "google", UserIdentity.subject == info["sub"]))
    if ident:  # đã liên kết theo sub — vẫn đúng tài khoản kể cả khi đổi email Google
        u = ident.user
    else:
        u = accounts.user_by_email(db, info["email"])
        if u and not u.email_verified_at and not (u.member or u.partner) and accounts.has_password(u):
            # Tài khoản chưa xác thực, chưa có hồ sơ mà người khác có thể đã tạo sẵn bằng email này → chủ email (Google)
            # nhận lại: bỏ mật khẩu cũ và đăng xuất mọi phiên của người tạo trước.
            u.password_hash = u.legacy_password_hash = None
            accounts.end_sessions(db, u.id)
        if not u:
            u, _ = accounts.get_or_create_user(db, info["email"], info["name"])
        ident = UserIdentity(user_id=u.id, provider="google", subject=info["sub"])
        db.add(ident)
    ident.email, ident.last_login_at = info["email"], now
    if info["picture"]:
        u.picture = info["picture"]
    if info["email"] == u.email:
        accounts.mark_email_verified(db, u, "Xác thực email qua đăng nhập Google")
    db.commit()
    if not accounts.user_usable(u) or _all_profiles_locked(u):
        return _login_error("khoa")

    resp = RedirectResponse(accounts.next_or_home(u, flow.get("next") or ""), status_code=303, headers=NO_STORE)
    accounts.open_session(db, u, request, resp)
    google_oauth.clear_flow(resp)
    return resp


@router.get("/auth/google/start")
def google_start(request: Request, next: str = ""):
    return _google_start(request, next)


@router.get("/auth/google/callback", name="google_callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    return _google_callback(request, code, state, error, db)


# Đường cũ (đã khai báo trên Google Cloud ở bản trước) — vẫn chạy
@router.get("/member/auth/google/start", include_in_schema=False)
def google_start_legacy(request: Request, next: str = ""):
    return _google_start(request, next)


@router.get("/member/auth/google/callback", include_in_schema=False)
def google_callback_legacy(request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    return _google_callback(request, code, state, error, db)


# ================================================================== chọn vai trò (/bat-dau)


@router.post("/onboarding/member", status_code=201)
def onboarding_member(request: Request, background: BackgroundTasks, raw: dict | None = Body(None), db: Session = Depends(get_db)):
    """Tạo hồ sơ thành viên (doanh nghiệp) cho tài khoản đang đăng nhập. Cần email đã xác thực."""
    from app.routes.public import ApiError, insert_member

    cfg = get_settings()
    _origin(request)
    u = _user(request, db)
    if not isinstance(raw, dict):
        return _fail(400, "Dữ liệu gửi lên không hợp lệ.")
    if not u.email_verified_at:
        return _fail(403, "Vui lòng xác thực email trước khi tạo hồ sơ doanh nghiệp.", headers={"X-Auth-Next": "/xac-thuc-email"})
    if u.member:
        return _fail(409, "Tài khoản đã có hồ sơ thành viên.", headers={"X-Auth-Next": accounts.MEMBER_HOME})
    d, errors = normalize({**raw, "email": u.email, "contact_name": raw.get("contact_name") or u.full_name})
    errors.pop("email", None)
    if errors:
        return _fail(422, "Vui lòng kiểm tra lại thông tin.", errors)
    rl_key = "onb:" + sha256(client_ip(request, cfg))
    if rate_limited(db, rl_key, cfg.rate_limit_per_hour, timedelta(hours=1)):
        return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút.")
    try:
        company = insert_member(db, d, u, client_ip(request, cfg), request.headers.get("user-agent", "")[:300], source="landing",
                                activity="Đăng ký thành viên (tài khoản LeadScan)", before_commit=lambda: add_hit(db, rl_key))
    except ApiError as e:
        return _fail(e.status, e.message, e.fields)
    background.add_task(enqueue_new_registration, company.id)  # email báo quản trị + chào mừng — sau khi trả lời
    n = accounts.safe_next(str(raw.get("next") or ""))
    return _out(u, redirect=n if n.startswith(("/thanh-vien", "/co-hoi/")) else "/thanh-vien/nap-tien")


@router.post("/onboarding/partner", status_code=201)
def onboarding_partner(request: Request, response: Response, raw: dict | None = Body(None), db: Session = Depends(get_db)):
    """Tạo hồ sơ đối tác cho tài khoản đang đăng nhập. Email chưa xác thực → gửi mã, kích hoạt sau khi nhập mã."""
    from app.routes import partner as partner_routes

    cfg = get_settings()
    _origin(request)
    u = _user(request, db)
    if not isinstance(raw, dict):
        return _fail(400, "Dữ liệu gửi lên không hợp lệ.")
    if u.partner:
        return _fail(409, "Tài khoản đã là đối tác.", headers={"X-Auth-Next": accounts.PARTNER_HOME})
    d, errors = partner_routes.normalize_signup({**raw, "email": u.email, "password": "khong-dung-toi",
                                                 "full_name": raw.get("full_name") or u.full_name})
    if errors:
        return _fail(422, "Vui lòng kiểm tra lại thông tin.", errors)
    if db.scalar(select(PartnerUser.id).where(PartnerUser.phone == d["phone"])):
        return partner_routes._taken_phone()
    rl_key = "ponb:" + sha256(client_ip(request, cfg))
    if rate_limited(db, rl_key, cfg.rate_limit_per_hour, timedelta(hours=1)):
        return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút.")
    out = partner_routes.create_partner(db, request, response, d, u, rl_key,
                                        f"Đăng ký đối tác ({PARTNER_KINDS[d['kind']]}) — tài khoản LeadScan", login=False)
    if isinstance(out, JSONResponse):
        return out
    db.refresh(u)
    # vừa chọn vai trò đối tác → vào cổng đối tác (kể cả khi tài khoản đã có hồ sơ thành viên); chưa xác thực → nhập mã
    redirect = accounts.PARTNER_HOME if u.partner and u.partner.email_verified_at else f"{accounts.PARTNER_VERIFY}?next={accounts.PARTNER_HOME}"
    return _out(u, otp=out["otp"], redirect=redirect)
