"""Đăng nhập bằng Google + trạng thái đăng nhập cho Header + hoàn tất hồ sơ doanh nghiệp (/api/member/*).

- GET  /api/member/auth/google/start?next=/…   → chuyển sang Google
- GET  /api/member/auth/google/callback         → Google chuyển về; mở phiên rồi chuyển tới trang phù hợp
- GET  /api/member/auth/state                   → Header trang công khai: đã đăng nhập chưa, là ai (không bao giờ 401)
- GET  /api/member/onboarding                   → thông tin tài khoản Google đang chờ hoàn tất hồ sơ
- POST /api/member/onboarding                   → tạo doanh nghiệp + tài khoản thành viên cho tài khoản Google đó

Tài khoản Google chưa có hồ sơ vẫn "đăng nhập" được (phiên chưa hoàn tất, app/google_oauth.py): trang công khai
hiện đã đăng nhập; vào cổng thành viên thì được chuyển tới /hoan-tat-dang-ky để nhập thông tin doanh nghiệp
(MST, ngành, quy mô, SĐT — bắt buộc với mọi thành viên). Không mở API cổng thành viên cho phiên chưa hoàn tất.
"""

import logging
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounts, google_oauth, member_auth, partner_auth
from app.config import get_settings
from app.db import get_db, utcnow
from app.google_oauth import GoogleError
from app.models import MemberUser, PartnerUser
from app.models_google import GoogleAccount
from app.registration_form import normalize
from app.security import add_hit, client_ip, origin_allowed, rate_limited, sha256
from app.worker import enqueue_new_registration

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/member")

LOGIN_PAGE = "/thanh-vien/dang-nhap"
ONBOARDING_PAGE = "/hoan-tat-dang-ky"
NO_STORE = {"Cache-Control": "no-store"}


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303, headers=NO_STORE)


def _fail(code: str) -> RedirectResponse:
    resp = _redirect(f"{LOGIN_PAGE}?loi={code}")
    google_oauth.clear_flow(resp)
    return resp


@router.get("/auth/google/start", name="google_start")
def google_start(request: Request, next: str = ""):
    if not google_oauth.enabled():
        return _fail("google-tat")
    resp = _redirect("/")
    resp.headers["location"] = google_oauth.start(request, resp, next)
    return resp


def _link(db: Session, ga: GoogleAccount, m: MemberUser | None, p: PartnerUser | None) -> None:
    """Gắn hồ sơ cùng email vào tài khoản Google (nếu hồ sơ chưa gắn với tài khoản Google khác)."""
    def free(col, uid: int) -> bool:
        return not db.scalar(select(GoogleAccount.id).where(col == uid, GoogleAccount.id != ga.id))

    if m and not ga.member_user_id and free(GoogleAccount.member_user_id, m.id):
        ga.member_user_id = m.id
    if p and not ga.partner_user_id and free(GoogleAccount.partner_user_id, p.id):
        ga.partner_user_id = p.id


@router.get("/auth/google/callback", name="google_callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    cfg = get_settings()
    if not google_oauth.enabled():
        return _fail("google-tat")
    if error:  # người dùng bấm Huỷ ở trang Google (access_denied) hoặc Google báo lỗi
        return _fail("google-huy" if error == "access_denied" else "google")
    key = "glogin:" + sha256(client_ip(request, cfg))
    if rate_limited(db, key, cfg.login_attempts_per_15min * 3, timedelta(minutes=15)):
        return _fail("nhieu-lan")
    add_hit(db, key)
    db.commit()
    try:
        flow = google_oauth.read_flow(request)
        if not state or state != flow["s"] or not code:
            raise GoogleError("google-het-han", "state không khớp")
        info = google_oauth.exchange(request, code, flow)
    except GoogleError as e:
        log.warning("Đăng nhập Google lỗi: %s", e)
        return _fail(e.code)

    ga = google_oauth.upsert_account(db, info)
    # Hồ sơ đã liên kết theo sub (kể cả khi email Google đã đổi) → hồ sơ cùng email đã xác thực
    m = ga.member_user or accounts.member_by_email(db, info["email"])
    p = ga.partner_user or accounts.partner_by_email(db, info["email"])
    _link(db, ga, m, p)
    next_path = flow.get("next") or ""

    if m or p:
        m_ok, p_ok = accounts.member_usable(m), accounts.partner_usable(p)
        if not m_ok and not p_ok:
            db.commit()
            return _fail("khoa")
        if p_ok and not p.email_verified_at:
            p.email_verified_at = utcnow()  # Google đã xác thực email → khỏi nhập mã OTP kích hoạt đối tác
        db.commit()
        to_partner = next_path.startswith("/doi-tac/") and "dang-nhap" not in next_path  # bấm nút Google ở trang đăng nhập đối tác
        if p_ok and (to_partner or not m_ok):
            dest = next_path if to_partner else accounts.PARTNER_HOME
        else:
            dest = next_path if next_path and not next_path.startswith(("/doi-tac", LOGIN_PAGE)) else "/thanh-vien"
        resp = _redirect(dest)
        google_oauth.destroy_pending(db, request, resp)
        accounts.open_sessions(db, m if m_ok else None, p if p_ok else None, request, resp)
    else:
        # Chưa có tài khoản LeadScan → đăng nhập ở trạng thái chưa hoàn tất, mời nhập thông tin doanh nghiệp
        db.commit()
        dest = ONBOARDING_PAGE + (f"?next={quote(next_path)}" if next_path and not next_path.startswith(LOGIN_PAGE) else "")
        resp = _redirect(dest)
        accounts.logout_all(db, request, resp)  # bỏ phiên cũ của người khác trên máy dùng chung
        google_oauth.create_pending(db, ga, request, resp)
    google_oauth.clear_flow(resp)
    return resp


def _picture(db: Session, *, member_id: int | None = None, partner_id: int | None = None) -> str:
    col, uid = (GoogleAccount.member_user_id, member_id) if member_id else (GoogleAccount.partner_user_id, partner_id)
    return db.scalar(select(GoogleAccount.picture).where(col == uid)) or ""


@router.get("/auth/state")
def auth_state(request: Request, db: Session = Depends(get_db)):
    """Trạng thái đăng nhập cho trang công khai (Header). Không lộ gì ngoài tên / email của chính người đang xem."""
    out: dict = {"status": "anon", "google": google_oauth.enabled()}
    m = member_auth.session_member(request, db)
    p = None if m else partner_auth.session_partner(request, db)
    if m:
        out.update(status="member", name=m.full_name, email=m.email, company=m.company.name, picture=_picture(db, member_id=m.id),
                   home="/thanh-vien", portals=accounts.portals_of(m))
    elif p:
        out.update(status="partner", name=p.full_name, email=p.email, picture=_picture(db, partner_id=p.id),
                   home=accounts.PARTNER_HOME if p.email_verified_at else "/doi-tac/xac-thuc", portals=accounts.portals_of(p))
    elif ga := google_oauth.pending_account(request, db):
        out.update(status="pending", name=ga.full_name, email=ga.email, picture=ga.picture, home=ONBOARDING_PAGE,
                   portals={"member": False, "partner": False})
    return JSONResponse(out, headers=NO_STORE)


# ------------------------------------------------------------------ hoàn tất hồ sơ doanh nghiệp


def _pending_or_401(request: Request, db: Session) -> GoogleAccount:
    ga = google_oauth.pending_account(request, db)
    if not ga:
        raise HTTPException(401, "Phiên đăng nhập Google đã hết hạn, vui lòng đăng nhập lại.")
    return ga


@router.get("/onboarding")
def onboarding_info(request: Request, db: Session = Depends(get_db)):
    ga = _pending_or_401(request, db)
    return JSONResponse({"email": ga.email, "full_name": ga.full_name, "picture": ga.picture}, headers=NO_STORE)


@router.post("/onboarding", status_code=201)
def onboarding_submit(request: Request, background: BackgroundTasks, raw: dict = Body(...), db: Session = Depends(get_db)):
    from app.routes.public import ApiError, insert_member  # tạo doanh nghiệp giống form đăng ký

    cfg = get_settings()
    if not origin_allowed(request, cfg):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")
    ga = _pending_or_401(request, db)
    if not isinstance(raw, dict):
        raise HTTPException(422, "Dữ liệu không hợp lệ.")

    def ok_response(dest: str) -> JSONResponse:
        return JSONResponse({"ok": True, "redirect": dest}, status_code=201, headers=NO_STORE)

    # Trong lúc chờ, email này đã có hồ sơ (vd tự đăng ký bằng form) → liên kết và đăng nhập luôn
    existing = accounts.member_by_email(db, ga.email)
    if existing:
        _link(db, ga, existing, accounts.partner_by_email(db, ga.email))
        db.commit()
        if not accounts.member_usable(existing):
            raise HTTPException(403, "Tài khoản đang bị khoá. Vui lòng liên hệ LeadScan.")
        resp = ok_response("/thanh-vien")
        google_oauth.destroy_pending(db, request, resp)
        accounts.open_sessions(db, existing, None, request, resp)
        return resp

    d, errors = normalize({**raw, "email": ga.email, "contact_name": raw.get("contact_name") or ga.full_name})
    errors.pop("email", None)
    if errors:
        return JSONResponse({"ok": False, "message": "Vui lòng kiểm tra lại thông tin.", "fields": errors}, status_code=422, headers=NO_STORE)

    rl_key = "greg:" + sha256(client_ip(request, cfg))
    if rate_limited(db, rl_key, cfg.rate_limit_per_hour, timedelta(hours=1)):
        raise HTTPException(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút.")
    partner = accounts.partner_by_email(db, ga.email)
    # Email đã là đối tác (đăng ký sau khi đăng nhập Google) → dùng chung mật khẩu đối tác; không thì chưa có mật khẩu
    pw_hash = partner.password_hash if partner else accounts.no_password_hash()
    try:
        company = insert_member(
            db, d, pw_hash, client_ip(request, cfg), request.headers.get("user-agent", "")[:300],
            source="google", activity="Đăng ký thành viên bằng tài khoản Google", before_commit=lambda: add_hit(db, rl_key),
        )
    except ApiError as e:
        return JSONResponse({"ok": False, "message": e.message, "fields": e.fields}, status_code=e.status, headers=NO_STORE)

    m = accounts.member_by_email(db, ga.email)
    _link(db, ga, m, partner)
    db.commit()
    background.add_task(enqueue_new_registration, company.id)  # email báo quản trị + chào mừng — sau khi trả lời, không bắt khách chờ

    next_path = google_oauth.safe_next(str(raw.get("next") or ""))
    resp = ok_response(next_path if next_path.startswith(("/thanh-vien", "/co-hoi/")) else "/thanh-vien/nap-tien")
    google_oauth.destroy_pending(db, request, resp)
    accounts.open_sessions(db, m, partner, request, resp)
    return resp
