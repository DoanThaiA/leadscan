"""Đăng nhập bằng Google — OAuth 2.0 Authorization Code + PKCE, OpenID Connect (chỉ phần giao thức).

Luồng (routes/auth.py):
  1. /api/auth/google/start  → tạo state + nonce + PKCE verifier, lưu vào cookie tạm ls_goauth (httpOnly, 10 phút)
     rồi chuyển sang trang đồng ý của Google.
  2. Google chuyển về /api/auth/google/callback?code=…&state=… → so state với cookie (chống CSRF đăng nhập),
     đổi code lấy id_token tại token endpoint, kiểm tra iss / aud / exp / nonce / email_verified.
  3. routes/auth.py tìm tài khoản theo UserIdentity (google, sub) hoặc email đã xác thực → mở phiên (app/accounts.py).

id_token nhận TRỰC TIẾP từ token endpoint của Google qua TLS (xác thực bằng client secret) nên theo OpenID Connect
Core 3.1.3.7 không bắt buộc kiểm chữ ký JWT; vẫn kiểm đủ các claim.
"""

import base64
import hashlib
import json
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import Request, Response

from app.accounts import safe_next
from app.config import Settings, get_settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

FLOW_COOKIE = "ls_goauth"
FLOW_PATH = "/api"  # callback mới /api/auth/google/… và đường cũ /api/member/auth/google/…
FLOW_TTL = 600  # giây — thời gian tối đa ở trang đồng ý của Google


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
