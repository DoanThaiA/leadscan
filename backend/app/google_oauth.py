"""Đăng nhập bằng Google — OAuth 2.0 Authorization Code + PKCE, OpenID Connect.

Luồng (routes/google_auth.py):
  1. /api/member/auth/google/start  → tạo state + nonce + PKCE verifier, lưu vào cookie tạm ls_goauth (httpOnly, 10 phút)
     rồi chuyển sang trang đồng ý của Google.
  2. Google chuyển về /api/member/auth/google/callback?code=…&state=… → so state với cookie (chống CSRF đăng nhập),
     đổi code lấy id_token tại token endpoint, kiểm tra iss / aud / exp / nonce / email_verified.
  3. Tìm hồ sơ theo "sub" (đã liên kết) hoặc email đã xác thực → mở phiên như đăng nhập mật khẩu (app/accounts.py).
     Chưa có hồ sơ → phiên "chưa hoàn tất" (PendingSession, cookie ls_pending) để hoàn tất hồ sơ doanh nghiệp.

id_token nhận TRỰC TIẾP từ token endpoint của Google qua TLS (xác thực bằng client secret) nên theo OpenID Connect
Core 3.1.3.7 không bắt buộc kiểm chữ ký JWT; vẫn kiểm đủ các claim.
"""

import base64
import hashlib
import json
import secrets
import time
from datetime import timedelta
from urllib.parse import urlencode

import httpx
from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import utcnow
from app.models_google import GoogleAccount, PendingSession
from app.security import client_ip, sha256

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

FLOW_COOKIE = "ls_goauth"
FLOW_PATH = "/api/member/auth/google"
FLOW_TTL = 600  # giây — thời gian tối đa ở trang đồng ý của Google

PENDING_COOKIE = "ls_pending"
PENDING_PATH = "/api"  # trang chủ (Header) cần đọc được trạng thái qua /api/member/auth/state


class GoogleError(Exception):
    """Đăng nhập Google không thành công — code dùng cho ?loi= trên trang đăng nhập."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


def enabled(cfg: Settings | None = None) -> bool:
    cfg = cfg or get_settings()
    return bool(cfg.google_client_id and cfg.google_client_secret)


def redirect_uri(request: Request, cfg: Settings) -> str:
    return cfg.google_redirect_uri or str(request.url_for("google_callback"))


def safe_next(v: str | None) -> str:
    """Chỉ nhận đường dẫn nội bộ (chống open redirect): /…, không //…, không /\\…"""
    v = (v or "").strip()
    if not v.startswith("/") or v.startswith("//") or v.startswith("/\\") or len(v) > 500 or any(c in v for c in "\r\n"):
        return ""
    return v


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


# ------------------------------------------------------------------ bước 1: chuyển sang Google


def start(request: Request, response: Response, next_path: str) -> str:
    """Trả về URL trang đồng ý của Google; đặt cookie ls_goauth giữ state / nonce / verifier / next."""
    cfg = get_settings()
    state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    flow = _b64url(json.dumps({"s": state, "n": nonce, "v": verifier, "next": safe_next(next_path)}).encode())
    response.set_cookie(FLOW_COOKIE, flow, max_age=FLOW_TTL, httponly=True, secure=cfg.cookie_secure, samesite="lax", path=FLOW_PATH)
    params = {
        "client_id": cfg.google_client_id,
        "redirect_uri": redirect_uri(request, cfg),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",  # máy dùng chung / nhiều tài khoản Google → luôn cho chọn
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def read_flow(request: Request) -> dict:
    raw = request.cookies.get(FLOW_COOKIE, "")
    try:
        flow = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        if all(isinstance(flow.get(k), str) and flow[k] for k in ("s", "n", "v")):
            return flow
    except (ValueError, TypeError):
        pass
    raise GoogleError("google-het-han", "thiếu / hỏng cookie ls_goauth")


def clear_flow(response: Response) -> None:
    response.delete_cookie(FLOW_COOKIE, path=FLOW_PATH)


# ------------------------------------------------------------------ bước 2: đổi code lấy thông tin người dùng


def _claims(id_token: str) -> dict:
    try:
        payload = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError, TypeError):
        raise GoogleError("google", "id_token không đọc được") from None


def exchange(request: Request, code: str, flow: dict) -> dict:
    """Đổi code → id_token, kiểm tra claim. Trả về {sub, email, name, picture}."""
    cfg = get_settings()
    try:
        r = httpx.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": cfg.google_client_id,
                "client_secret": cfg.google_client_secret,
                "redirect_uri": redirect_uri(request, cfg),
                "grant_type": "authorization_code",
                "code_verifier": flow["v"],
            },
            timeout=15,
        )
    except httpx.HTTPError as e:
        raise GoogleError("google", f"không gọi được token endpoint: {e}") from None
    if r.status_code != 200:
        raise GoogleError("google", f"token endpoint {r.status_code}: {r.text[:300]}")
    try:
        id_token = r.json().get("id_token") or ""
    except ValueError:
        id_token = ""
    c = _claims(id_token)
    if c.get("iss") not in ISSUERS or c.get("aud") != cfg.google_client_id:
        raise GoogleError("google", "sai iss / aud")
    try:
        if float(c.get("exp", 0)) < time.time() - 60:
            raise GoogleError("google", "id_token hết hạn")
    except (TypeError, ValueError):
        raise GoogleError("google", "exp không hợp lệ") from None
    if not secrets.compare_digest(str(c.get("nonce", "")), flow["n"]):
        raise GoogleError("google", "sai nonce")
    email = str(c.get("email") or "").strip().lower()
    if not email or c.get("email_verified") not in (True, "true"):
        raise GoogleError("google-email", "email Google chưa xác thực")
    sub = str(c.get("sub") or "")
    if not sub or len(sub) > 64:
        raise GoogleError("google", "thiếu sub")
    return {"sub": sub, "email": email[:150], "name": str(c.get("name") or "").strip()[:100], "picture": str(c.get("picture") or "")[:500]}


def upsert_account(db: Session, info: dict) -> GoogleAccount:
    ga = db.scalar(select(GoogleAccount).where(GoogleAccount.sub == info["sub"]))
    if not ga:
        ga = GoogleAccount(sub=info["sub"], email=info["email"])
        db.add(ga)
    ga.email = info["email"]
    ga.full_name = info["name"] or ga.full_name or info["email"].split("@")[0][:100]
    ga.picture = info["picture"]
    ga.last_login_at = utcnow()
    db.flush()
    return ga


# ------------------------------------------------------------------ phiên "chưa hoàn tất hồ sơ"


def create_pending(db: Session, ga: GoogleAccount, request: Request, response: Response) -> None:
    cfg = get_settings()
    token = secrets.token_urlsafe(32)
    db.add(PendingSession(token_hash=sha256(token), google_account_id=ga.id, expires_at=utcnow() + timedelta(days=cfg.session_days), ip=client_ip(request, cfg)))
    db.commit()
    response.set_cookie(PENDING_COOKIE, token, max_age=cfg.session_days * 86400, httponly=True, secure=cfg.cookie_secure, samesite="lax", path=PENDING_PATH)


def pending_account(request: Request, db: Session) -> GoogleAccount | None:
    """Tài khoản Google đang ở phiên chưa hoàn tất (chưa liên kết hồ sơ nào)."""
    token = request.cookies.get(PENDING_COOKIE)
    if not token:
        return None
    sess = db.scalar(select(PendingSession).where(PendingSession.token_hash == sha256(token), PendingSession.expires_at > utcnow()))
    if not sess or sess.account.member_user_id or sess.account.partner_user_id:
        return None
    return sess.account


def destroy_pending(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(PENDING_COOKIE)
    if token:
        db.execute(delete(PendingSession).where(PendingSession.token_hash == sha256(token)))
        db.commit()
    response.delete_cookie(PENDING_COOKIE, path=PENDING_PATH)
