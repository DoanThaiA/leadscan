"""Đăng nhập bằng Google: tài khoản đã có, tài khoản mới (hoàn tất hồ sơ), lỗi state / nonce / email, trạng thái Header."""

import base64
import json
import time
from urllib.parse import parse_qs, urlparse

import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.db import new_session
from app.google_oauth import TOKEN_URL
from app.models import Company, MemberUser, PartnerUser
from app.models_google import GoogleAccount
from tests.conftest import MEMBER_PW, register, valid_form

CLIENT_ID = "test-client.apps.googleusercontent.com"


@pytest.fixture(autouse=True)
def google_env(monkeypatch):
    monkeypatch.setenv("LEADSCAN_GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("LEADSCAN_GOOGLE_CLIENT_SECRET", "test-secret")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def new_client() -> TestClient:
    from app.main import app

    return TestClient(app)


def _jwt(claims: dict) -> str:
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{enc({'alg': 'RS256'})}.{enc(claims)}.chu-ky"


def start(c: TestClient, next: str = "") -> dict:
    r = c.get("/api/member/auth/google/start", params={"next": next} if next else None, follow_redirects=False)
    assert r.status_code == 303, r.text
    loc = urlparse(r.headers["location"])
    assert loc.netloc == "accounts.google.com"
    q = {k: v[0] for k, v in parse_qs(loc.query).items()}
    assert q["client_id"] == CLIENT_ID and q["code_challenge_method"] == "S256" and q["scope"] == "openid email profile"
    return q


def google_login(c: TestClient, email="khach@gmail.com", sub="g-1001", next="", state=None, **claims):
    q = start(c, next)
    payload = {
        "iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": int(time.time()) + 3600, "sub": sub,
        "email": email, "email_verified": True, "name": "Lê Văn Google", "picture": "https://lh3.googleusercontent.com/a/x",
        "nonce": q["nonce"],
    }
    payload.update(claims)
    with respx.mock:
        route = respx.post(TOKEN_URL).respond(200, json={"id_token": _jwt(payload), "access_token": "x"})
        r = c.get("/api/member/auth/google/callback", params={"code": "auth-code", "state": state or q["state"]}, follow_redirects=False)
        if state is None:
            sent = parse_qs(route.calls.last.request.content.decode())
            assert sent["code_verifier"][0] and sent["client_secret"][0] == "test-secret"
    assert r.status_code == 303, r.text
    return r.headers["location"]


def state(c: TestClient) -> dict:
    r = c.get("/api/member/auth/state")
    assert r.status_code == 200
    return r.json()


def onboarding_form(**over) -> dict:
    f = valid_form(**{"tax_code": "0109998887", **over})
    for k in ("email", "password", "password_confirm", "elapsed_ms", "website_url"):
        f.pop(k)
    return f


# ------------------------------------------------------------------ bật / tắt


def test_disabled_without_credentials(monkeypatch):
    monkeypatch.setenv("LEADSCAN_GOOGLE_CLIENT_ID", "")
    get_settings.cache_clear()
    c = new_client()
    assert state(c) == {"status": "anon", "google": False}
    r = c.get("/api/member/auth/google/start", follow_redirects=False)
    assert r.headers["location"] == "/thanh-vien/dang-nhap?loi=google-tat"


# ------------------------------------------------------------------ tài khoản mới


def test_new_google_user_is_logged_in_pending_then_completes_profile():
    c = new_client()
    assert state(c)["status"] == "anon"
    assert google_login(c) == "/hoan-tat-dang-ky"

    st = state(c)
    assert st["status"] == "pending" and st["name"] == "Lê Văn Google" and st["email"] == "khach@gmail.com" and st["home"] == "/hoan-tat-dang-ky"
    assert c.get("/api/member/auth/me").status_code == 401  # chưa có doanh nghiệp → chưa mở API cổng thành viên
    assert c.get("/api/member/onboarding").json()["email"] == "khach@gmail.com"

    r = c.post("/api/member/onboarding", json={"agree": True})
    assert r.status_code == 422 and {"tax_code", "company_name", "phone"} <= set(r.json()["fields"])
    assert "email" not in r.json()["fields"] and "contact_name" not in r.json()["fields"]  # lấy từ Google

    r = c.post("/api/member/onboarding", json=onboarding_form(contact_name="", email="khac@x.vn"))
    assert r.status_code == 201, r.text
    assert r.json()["redirect"] == "/thanh-vien/nap-tien"

    me = c.get("/api/member/auth/me").json()
    assert me["email"] == "khach@gmail.com" and me["full_name"] == "Lê Văn Google" and me["has_password"] is False
    st = state(c)
    assert st["status"] == "member" and st["company"] == "Công ty TNHH Bao Bì Minh An" and st["picture"].startswith("https://lh3")
    with new_session() as db:
        assert db.scalar(select(Company.source).where(Company.tax_code == "0109998887")) == "google"
        ga = db.scalar(select(GoogleAccount))
        assert ga.member_user.email == "khach@gmail.com"
    assert c.post("/api/member/onboarding", json=onboarding_form()).status_code == 401  # hết phiên chờ

    # Chưa có mật khẩu → không đăng nhập bằng mật khẩu được; đặt lần đầu không cần mật khẩu hiện tại
    c2 = new_client()
    assert c2.post("/api/member/auth/login", json={"email": "khach@gmail.com", "password": ""}).status_code in (401, 422)
    assert c.post("/api/member/auth/password", json={"current_password": "", "new_password": "matkhau-moi-12345"}).status_code == 204
    assert c.get("/api/member/auth/me").json()["has_password"] is True
    assert c2.post("/api/member/auth/login", json={"email": "khach@gmail.com", "password": "matkhau-moi-12345"}).status_code == 200
    # Đã có mật khẩu → đổi phải nhập đúng mật khẩu hiện tại
    assert c.post("/api/member/auth/password", json={"current_password": "", "new_password": "matkhau-moi-99999"}).status_code == 400

    # Lần sau đăng nhập Google → vào thẳng cổng thành viên
    c3 = new_client()
    assert google_login(c3) == "/thanh-vien"
    assert c3.get("/api/member/auth/me").status_code == 200


def test_onboarding_duplicate_tax_code(client):
    register(client)  # MST 0101234567
    c = new_client()
    google_login(c)
    r = c.post("/api/member/onboarding", json=onboarding_form(tax_code="0101234567"))
    assert r.status_code == 409 and "tax_code" in r.json()["fields"]
    assert state(c)["status"] == "pending"


def test_onboarding_when_email_registered_meanwhile_links_account(client):
    c = new_client()
    google_login(c, email="a@minhan.vn")
    register(client)  # đăng ký bằng form với cùng email
    r = c.post("/api/member/onboarding", json=onboarding_form())
    assert r.status_code == 201 and r.json()["redirect"] == "/thanh-vien"
    assert c.get("/api/member/auth/me").json()["email"] == "a@minhan.vn"


def test_pending_next_is_kept_and_logout_clears_pending():
    c = new_client()
    assert google_login(c, next="/co-hoi/LS-123?mua=1") == "/hoan-tat-dang-ky?next=/co-hoi/LS-123%3Fmua%3D1"
    r = c.post("/api/member/onboarding", json={**onboarding_form(), "next": "/co-hoi/LS-123?mua=1"})
    assert r.json()["redirect"] == "/co-hoi/LS-123?mua=1"

    c2 = new_client()
    google_login(c2, email="khac@gmail.com", sub="g-2002")
    assert state(c2)["status"] == "pending"
    assert c2.post("/api/member/auth/logout").status_code == 204
    assert state(c2)["status"] == "anon"


# ------------------------------------------------------------------ tài khoản đã có


def test_existing_member_logs_in_by_verified_email_then_by_sub(client):
    register(client)  # email a@minhan.vn
    c = new_client()
    assert google_login(c, email="A@MinhAn.vn", next="/thanh-vien/kho") == "/thanh-vien/kho"
    me = c.get("/api/member/auth/me").json()
    assert me["email"] == "a@minhan.vn" and me["has_password"] is True
    assert state(c)["status"] == "member"

    # Đổi email Google sau này → vẫn vào đúng hồ sơ đã liên kết theo sub
    c2 = new_client()
    assert google_login(c2, email="email-moi@gmail.com") == "/thanh-vien"
    assert c2.get("/api/member/auth/me").json()["email"] == "a@minhan.vn"


def test_open_redirect_blocked(client):
    register(client)
    for bad in ("//evil.com", "https://evil.com", "/\\evil.com"):
        c = new_client()
        assert google_login(c, email="a@minhan.vn", next=bad) == "/thanh-vien"


def test_locked_member(client):
    register(client)
    with new_session() as db:
        db.scalar(select(MemberUser)).is_active = False
        db.commit()
    c = new_client()
    assert google_login(c, email="a@minhan.vn") == "/thanh-vien/dang-nhap?loi=khoa"
    assert state(c)["status"] == "anon"


def test_partner_only_account_is_verified_and_opens_partner_portal(monkeypatch):
    from app.services import otp
    from tests.test_partner import signup_form

    monkeypatch.setattr(otp, "deliver", lambda *a, **k: "test")  # không gửi mail
    c = new_client()
    assert c.post("/api/partner/auth/register", json=signup_form()).status_code == 201
    c2 = new_client()
    assert google_login(c2, email="binh@gmail.com") == "/doi-tac/tong-quan"
    assert c2.get("/api/partner/auth/me").status_code == 200
    assert c2.get("/api/member/auth/me").status_code == 401
    st = state(c2)
    assert st["status"] == "partner" and st["home"] == "/doi-tac/tong-quan"
    with new_session() as db:
        assert db.scalar(select(PartnerUser.email_verified_at)) is not None  # Google xác thực email thay OTP


# ------------------------------------------------------------------ lỗi


def test_state_mismatch_rejected():
    c = new_client()
    assert google_login(c, state="gia-mao") == "/thanh-vien/dang-nhap?loi=google-het-han"
    assert state(c)["status"] == "anon"


def test_callback_without_flow_cookie_rejected():
    c = new_client()
    r = c.get("/api/member/auth/google/callback", params={"code": "x", "state": "y"}, follow_redirects=False)
    assert r.headers["location"] == "/thanh-vien/dang-nhap?loi=google-het-han"


@pytest.mark.parametrize(
    "claims, code",
    [
        ({"nonce": "khac"}, "google"),
        ({"aud": "client-khac"}, "google"),
        ({"iss": "https://evil.com"}, "google"),
        ({"exp": int(time.time()) - 3600}, "google"),
        ({"email_verified": False}, "google-email"),
    ],
)
def test_bad_id_token_rejected(claims, code):
    c = new_client()
    assert google_login(c, **claims) == f"/thanh-vien/dang-nhap?loi={code}"
    assert state(c)["status"] == "anon"
    with new_session() as db:
        assert db.scalar(select(GoogleAccount.id)) is None


def test_user_cancels_on_google():
    c = new_client()
    start(c)
    r = c.get("/api/member/auth/google/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert r.headers["location"] == "/thanh-vien/dang-nhap?loi=google-huy"


def test_token_endpoint_error():
    c = new_client()
    q = start(c)
    with respx.mock:
        respx.post(TOKEN_URL).respond(400, json={"error": "invalid_grant"})
        r = c.get("/api/member/auth/google/callback", params={"code": "x", "state": q["state"]}, follow_redirects=False)
    assert r.headers["location"] == "/thanh-vien/dang-nhap?loi=google"


def test_member_password_login_unchanged(client):
    register(client)
    c = new_client()
    assert c.post("/api/member/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW}).status_code == 200
    assert state(c)["status"] == "member"
