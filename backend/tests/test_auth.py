"""Tài khoản dùng chung (/api/auth/*, /api/onboarding/*): đăng ký → xác thực email → chọn vai trò; đăng nhập email
và Google; quên / đổi mật khẩu; phiên cũ trước khi gộp tài khoản vẫn dùng được."""

import base64
import json
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.db import new_session, utcnow
from app.google_oauth import TOKEN_URL
from app.models import Company, MemberUser, PartnerUser
from app.models_auth import User, UserCode, UserIdentity, UserSession
from app.security import sha256
from tests.conftest import MEMBER_PW, register, valid_form

CLIENT_ID = "test-client.apps.googleusercontent.com"
PW = "mat-khau-moi-123"


@pytest.fixture(autouse=True)
def google_env(monkeypatch):
    monkeypatch.setenv("LEADSCAN_GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("LEADSCAN_GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("LEADSCAN_GOOGLE_REDIRECT_URI", "")  # không lấy giá trị của backend/.env máy dev
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def mails(monkeypatch):
    """Bắt mã OTP + link đặt lại mật khẩu thay vì gửi email: {"otp": [(email, mã)], "reset": [(email, token)]}."""
    from app.services import email_codes, notify

    box: dict[str, list] = {"otp": [], "reset": []}
    monkeypatch.setattr(email_codes, "deliver", lambda cfg, email, code, name="": box["otp"].append((email, code)) or "test")
    monkeypatch.setattr(notify, "send_password_reset", lambda cfg, email, name, token: box["reset"].append((email, token)) or True)
    monkeypatch.setattr(notify, "send_partner_password_reset", lambda cfg, email, name, token: box["reset"].append((email, token)) or True)
    return box


def new_client() -> TestClient:
    from app.main import app

    return TestClient(app)


def me(c: TestClient) -> dict:
    r = c.get("/api/auth/me")
    assert r.status_code == 200
    return r.json()


def signup(c: TestClient, email="an@congty.vn", **over):
    body = {"full_name": "Trần Văn An", "email": email, "password": PW, "agree": True, "elapsed_ms": 5000, "website_url": ""}
    body.update(over)
    return c.post("/api/auth/register", json=body)


def company_form(**over) -> dict:
    f = valid_form(**{"tax_code": "0109998887", **over})
    for k in ("email", "password", "password_confirm", "elapsed_ms", "website_url"):
        f.pop(k)
    return f


def partner_form(**over) -> dict:
    f = {"full_name": "Trần Văn An", "phone": "0912 345 678", "kind": "personal", "industries": ["Bao bì & in ấn"],
         "regions": ["Bắc Ninh"], "agree": True}
    f.update(over)
    return f


def verified_user(c: TestClient, mails, email="an@congty.vn") -> None:
    assert signup(c, email).status_code == 201
    code = [x for e, x in mails["otp"] if e == email][-1]
    assert c.post("/api/auth/verify-email", json={"code": code}).status_code == 200


# ================================================================== đăng ký → xác thực → chọn vai trò


def test_anonymous_me():
    j = me(new_client())
    assert j["user"] is None and j["member"] is None and j["partner"] is None and j["google"] is True and j["home"] == "/"


def test_register_validation_and_bots(mails):
    c = new_client()
    r = signup(c, email="x", full_name="", password="ngan", agree=False)
    assert r.status_code == 422 and set(r.json()["fields"]) == {"full_name", "email", "password", "agree"}
    assert signup(c, website_url="http://spam").status_code == 400  # honeypot
    assert signup(c, elapsed_ms=200).status_code == 429  # điền quá nhanh
    assert me(c)["user"] is None and not mails["otp"]


def test_register_verify_then_create_member(mails):
    c = new_client()
    r = signup(c, email=" An@CongTy.vn ")
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["user"]["email"] == "an@congty.vn" and j["user"]["email_verified"] is False and j["user"]["has_password"] is True
    assert j["member"] is None and j["partner"] is None and j["home"] == "/"
    assert j["otp"]["sent"] is True and mails["otp"][0][0] == "an@congty.vn"
    assert c.cookies.get("ls_session")
    assert signup(new_client(), email="an@congty.vn").status_code == 409  # email đã có tài khoản

    # chưa có hồ sơ → cổng thành viên trả 401 kèm gợi ý /bat-dau
    r = c.get("/api/member/auth/me")
    assert r.status_code == 401 and r.headers["x-auth-next"] == "/bat-dau"
    # tạo hồ sơ doanh nghiệp cần email đã xác thực
    r = c.post("/api/onboarding/member", json=company_form())
    assert r.status_code == 403 and r.headers["x-auth-next"] == "/xac-thuc-email"

    st = c.get("/api/auth/verify-email").json()
    assert st["verified"] is False and st["email"].endswith("@congty.vn") and "•" in st["email"] and st["resend_after"] > 0
    wrong = "000000" if mails["otp"][0][1] != "000000" else "111111"
    assert c.post("/api/auth/verify-email", json={"code": wrong}).status_code == 400
    r = c.post("/api/auth/verify-email", json={"code": mails["otp"][0][1]})
    assert r.status_code == 200 and r.json()["user"]["email_verified"] is True
    assert c.post("/api/auth/verify-email/send").status_code == 409  # đã xác thực

    r = c.post("/api/onboarding/member", json={"agree": True})
    assert r.status_code == 422 and {"tax_code", "company_name", "phone"} <= set(r.json()["fields"])
    assert "email" not in r.json()["fields"] and "contact_name" not in r.json()["fields"]  # lấy từ tài khoản
    r = c.post("/api/onboarding/member", json=company_form(contact_name=""))
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["redirect"] == "/thanh-vien/nap-tien" and j["home"] == "/thanh-vien" and j["member"]["company"] == "Công ty TNHH Bao Bì Minh An"
    m = c.get("/api/member/auth/me").json()
    assert m["email"] == "an@congty.vn" and m["full_name"] == "Trần Văn An" and m["has_password"] is True
    assert c.post("/api/onboarding/member", json=company_form()).status_code == 409
    with new_session() as db:
        assert db.scalar(select(MemberUser.user_id)) == db.scalar(select(User.id))


def test_onboarding_member_duplicate_tax_code(client, mails):
    register(client)  # MST 0101234567
    c = new_client()
    verified_user(c, mails)
    r = c.post("/api/onboarding/member", json=company_form(tax_code="0101234567"))
    assert r.status_code == 409 and "tax_code" in r.json()["fields"]
    assert me(c)["member"] is None


def test_onboarding_member_keeps_next(mails):
    c = new_client()
    verified_user(c, mails)
    r = c.post("/api/onboarding/member", json={**company_form(), "next": "/co-hoi/LS-123?mua=1"})
    assert r.json()["redirect"] == "/co-hoi/LS-123?mua=1"


def test_onboarding_partner_unverified_then_verify_activates(mails):
    c = new_client()
    assert signup(c).status_code == 201
    r = c.post("/api/onboarding/partner", json=partner_form(agree=False))
    assert r.status_code == 422 and "agree" in r.json()["fields"]
    r = c.post("/api/onboarding/partner", json=partner_form())
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["partner"]["verified"] is False and j["redirect"] == "/xac-thuc-email?next=/doi-tac/tong-quan" and j["home"] == "/xac-thuc-email"
    assert c.get("/api/partner/auth/me").json()["email"] == "an@congty.vn"
    assert c.get("/api/partner/submission-options").status_code == 403  # chưa kích hoạt
    assert c.post("/api/onboarding/partner", json=partner_form()).status_code == 409

    c.post("/api/auth/verify-email", json={"code": mails["otp"][-1][1]})
    j = me(c)
    assert j["partner"]["verified"] is True and j["home"] == "/doi-tac/tong-quan"
    assert c.get("/api/partner/submission-options").status_code == 200


def test_onboarding_partner_when_verified_is_active_immediately(mails):
    c = new_client()
    verified_user(c, mails)
    n = len(mails["otp"])
    r = c.post("/api/onboarding/partner", json=partner_form())
    assert r.status_code == 201 and r.json()["redirect"] == "/doi-tac/tong-quan" and r.json()["otp"]["verified"] is True
    assert len(mails["otp"]) == n  # không gửi mã nữa
    # 1 tài khoản có thể có cả 2 hồ sơ
    assert c.post("/api/onboarding/member", json=company_form()).status_code == 201
    j = me(c)
    assert j["member"]["active"] and j["partner"]["active"] and j["home"] == "/thanh-vien"


def test_onboarding_partner_phone_taken(mails):
    c = new_client()
    verified_user(c, mails)
    assert c.post("/api/onboarding/partner", json=partner_form()).status_code == 201
    c2 = new_client()
    verified_user(c2, mails, email="khac@congty.vn")
    r = c2.post("/api/onboarding/partner", json=partner_form())
    assert r.status_code == 409 and "phone" in r.json()["fields"]


# ================================================================== đăng nhập / đăng xuất


def test_login_redirects(client, mails):
    register(client)  # thành viên a@minhan.vn / MEMBER_PW (form cũ)
    c = new_client()
    assert c.post("/api/auth/login", json={"email": "a@minhan.vn", "password": "sai"}).status_code == 401
    r = c.post("/api/auth/login", json={"email": " A@MinhAn.vn ", "password": MEMBER_PW, "next": "/thanh-vien/kho"})
    assert r.status_code == 200 and r.json()["redirect"] == "/thanh-vien/kho"
    assert c.get("/api/member/auth/me").status_code == 200
    for bad in ("//evil.com", "https://evil.com", "/\\evil.com", "/dang-nhap"):
        r = new_client().post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW, "next": bad})
        assert r.json()["redirect"] == "/thanh-vien"

    # tài khoản chưa có hồ sơ: vào trang cổng thành viên → mời tạo hồ sơ rồi quay lại
    verified_user(new_client(), mails, email="moi@congty.vn")
    r = new_client().post("/api/auth/login", json={"email": "moi@congty.vn", "password": PW, "next": "/thanh-vien/kho"})
    assert r.json()["redirect"] == "/bat-dau?vai-tro=thanh-vien&next=/thanh-vien/kho"
    r = new_client().post("/api/auth/login", json={"email": "moi@congty.vn", "password": PW})
    assert r.json()["redirect"] == "/"


def test_login_locked(client):
    register(client)
    with new_session() as db:
        db.scalar(select(MemberUser)).is_active = False
        db.commit()
    assert new_client().post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW}).status_code == 403
    with new_session() as db:
        db.scalar(select(MemberUser)).is_active = True
        db.scalar(select(User)).status = "locked"
        db.commit()
    assert new_client().post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW}).status_code == 403


def test_logout_and_one_session_for_both_portals(mails):
    c = new_client()
    verified_user(c, mails)
    c.post("/api/onboarding/member", json=company_form())
    c.post("/api/onboarding/partner", json=partner_form())
    assert c.get("/api/member/auth/me").status_code == 200 and c.get("/api/partner/auth/me").status_code == 200
    assert c.post("/api/auth/logout").status_code == 204
    assert me(c)["user"] is None
    assert c.get("/api/member/auth/me").status_code == 401 and c.get("/api/partner/auth/me").status_code == 401


def test_legacy_cookies_still_work(client):
    """Cookie phiên trước khi gộp tài khoản (ls_member / ls_partner / ls_pending) — migration giữ token_hash."""
    register(client)
    with new_session() as db:
        u = db.scalar(select(User))
        for t in ("tok-member", "tok-partner"):
            db.add(UserSession(token_hash=sha256(t), user_id=u.id, expires_at=utcnow() + timedelta(days=1)))
        db.commit()
    for name, tok in (("ls_member", "tok-member"), ("ls_partner", "tok-partner")):
        c = new_client()
        c.cookies.set(name, tok)
        assert c.get("/api/member/auth/me").status_code == 200, name
        assert me(c)["user"]["email"] == "a@minhan.vn"
        assert c.post("/api/auth/logout").status_code == 204
    with new_session() as db:
        assert db.scalar(select(UserSession.id).where(UserSession.token_hash == sha256("tok-member"))) is None


# ================================================================== mật khẩu


def test_forgot_and_reset(client, mails):
    register(client)
    other = new_client()
    assert other.post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW}).status_code == 200
    c = new_client()
    r = c.post("/api/auth/forgot", json={"email": "khong-co@x.vn"})
    assert r.status_code == 200 and not mails["reset"]
    assert c.post("/api/auth/forgot", json={"email": "A@minhan.vn"}).json() == r.json()  # cùng thông báo
    token = mails["reset"][-1][1]
    assert c.post("/api/auth/reset", json={"token": "sai", "password": PW}).status_code == 400
    r = c.post("/api/auth/reset", json={"token": token, "password": PW})
    assert r.status_code == 200 and r.json()["redirect"] == "/thanh-vien" and r.json()["user"]["email_verified"] is True
    assert c.get("/api/member/auth/me").status_code == 200  # đăng nhập luôn
    assert other.get("/api/member/auth/me").status_code == 401  # phiên cũ bị đăng xuất
    assert c.post("/api/auth/reset", json={"token": token, "password": PW}).status_code == 400  # dùng 1 lần
    assert new_client().post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW}).status_code == 401
    assert new_client().post("/api/auth/login", json={"email": "a@minhan.vn", "password": PW}).status_code == 200


def test_legacy_reset_token_and_old_endpoints(client, mails):
    """Link đặt lại mật khẩu gửi từ API cũ dùng được ở API mới và ngược lại."""
    register(client)
    new_client().post("/api/member/auth/forgot", json={"email": "a@minhan.vn"})
    token = mails["reset"][-1][1]
    assert new_client().post("/api/auth/reset", json={"token": token, "password": PW}).status_code == 200
    new_client().post("/api/auth/forgot", json={"email": "a@minhan.vn"})
    assert new_client().post("/api/member/auth/reset", json={"token": mails["reset"][-1][1], "password": MEMBER_PW}).status_code == 204


def test_change_password_keeps_current_session(client):
    register(client)
    c, other = new_client(), new_client()
    for x in (c, other):
        x.post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW})
    r = c.post("/api/auth/password", json={"current_password": "sai", "new_password": PW})
    assert r.status_code == 400
    assert c.post("/api/auth/password", json={"current_password": MEMBER_PW, "new_password": PW}).status_code == 204
    assert c.get("/api/member/auth/me").status_code == 200
    assert other.get("/api/member/auth/me").status_code == 401


# ================================================================== Google


def _jwt(claims: dict) -> str:
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{enc({'alg': 'RS256'})}.{enc(claims)}.chu-ky"


def g_start(c: TestClient, next: str = "", path="/api/auth/google/start") -> dict:
    r = c.get(path, params={"next": next} if next else None, follow_redirects=False)
    assert r.status_code == 303, r.text
    loc = urlparse(r.headers["location"])
    assert loc.netloc == "accounts.google.com"
    q = {k: v[0] for k, v in parse_qs(loc.query).items()}
    assert q["client_id"] == CLIENT_ID and q["code_challenge_method"] == "S256" and q["scope"] == "openid email profile"
    assert q["redirect_uri"].endswith("/api/auth/google/callback")
    return q


def google(c: TestClient, email="khach@gmail.com", sub="g-1001", next="", state=None, callback="/api/auth/google/callback", **claims) -> str:
    q = g_start(c, next)
    payload = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": int(time.time()) + 3600, "sub": sub, "email": email,
               "email_verified": True, "name": "Lê Văn Google", "picture": "https://lh3.googleusercontent.com/a/x", "nonce": q["nonce"]}
    payload.update(claims)
    with respx.mock:
        route = respx.post(TOKEN_URL).respond(200, json={"id_token": _jwt(payload), "access_token": "x"})
        r = c.get(callback, params={"code": "auth-code", "state": state or q["state"]}, follow_redirects=False)
        if state is None and route.called:
            sent = parse_qs(route.calls.last.request.content.decode())
            assert sent["code_verifier"][0] and sent["client_secret"][0] == "test-secret"
    assert r.status_code == 303, r.text
    return r.headers["location"]


def test_google_disabled(monkeypatch):
    monkeypatch.setenv("LEADSCAN_GOOGLE_CLIENT_ID", "")
    get_settings.cache_clear()
    c = new_client()
    assert me(c)["google"] is False
    assert c.get("/api/auth/google/start", follow_redirects=False).headers["location"] == "/dang-nhap?loi=google-tat"


def test_google_new_user_lands_on_home_then_creates_member():
    c = new_client()
    assert google(c) == "/"  # chưa có hồ sơ → trang chủ (đã đăng nhập), hoàn tất hồ sơ sau
    j = me(c)
    assert j["user"]["email"] == "khach@gmail.com" and j["user"]["email_verified"] and j["user"]["has_password"] is False
    assert j["user"]["picture"].startswith("https://lh3") and j["member"] is None
    assert c.get("/api/member/auth/me").status_code == 401
    r = c.post("/api/onboarding/member", json=company_form())  # Google đã xác thực email → tạo hồ sơ được ngay
    assert r.status_code == 201, r.text
    assert c.get("/api/member/auth/me").json()["has_password"] is False
    # đặt mật khẩu lần đầu không cần mật khẩu cũ
    assert c.post("/api/auth/password", json={"new_password": PW}).status_code == 204
    assert new_client().post("/api/auth/login", json={"email": "khach@gmail.com", "password": PW}).status_code == 200
    # lần sau đăng nhập Google → vào thẳng cổng thành viên
    assert google(new_client()) == "/thanh-vien"


def test_google_without_password_login_hint():
    google(new_client())
    r = new_client().post("/api/auth/login", json={"email": "khach@gmail.com", "password": "gi-cung-duoc"})
    assert r.status_code == 401 and "Google" in r.json()["detail"]


def test_google_links_existing_member_and_follows_sub(client):
    register(client)  # a@minhan.vn
    c = new_client()
    assert google(c, email="A@MinhAn.vn", next="/thanh-vien/kho") == "/thanh-vien/kho"
    assert c.get("/api/member/auth/me").json()["email"] == "a@minhan.vn"
    with new_session() as db:
        assert db.scalar(select(UserIdentity.subject)) == "g-1001"
        assert db.scalar(select(User.email_verified_at)) is not None
    # đổi email Google sau này → vẫn đúng tài khoản đã liên kết theo sub
    assert google(new_client(), email="email-moi@gmail.com") == "/thanh-vien"
    assert new_client().post("/api/auth/login", json={"email": "a@minhan.vn", "password": MEMBER_PW}).status_code == 200  # mật khẩu giữ nguyên


def test_google_takes_over_unverified_account_without_profile(mails):
    """Ai đó đăng ký trước bằng email người khác (chưa xác thực, chưa có hồ sơ) → chủ email vào bằng Google lấy lại."""
    squatter = new_client()
    assert signup(squatter, email="khach@gmail.com").status_code == 201
    assert google(new_client()) == "/"
    assert me(squatter)["user"] is None  # phiên người tạo trước bị đăng xuất
    assert new_client().post("/api/auth/login", json={"email": "khach@gmail.com", "password": PW}).status_code == 401


def test_google_partner_only_unverified_becomes_active(mails):
    c = new_client()
    assert signup(c, email="khach@gmail.com").status_code == 201
    c.post("/api/onboarding/partner", json=partner_form())
    c2 = new_client()
    assert google(c2) == "/doi-tac/tong-quan"
    assert c2.get("/api/partner/submission-options").status_code == 200
    with new_session() as db:
        assert db.scalar(select(PartnerUser.email_verified_at)) is not None


def test_google_legacy_callback_path_and_locked(client):
    register(client)
    c = new_client()
    q = g_start(c, path="/api/member/auth/google/start")  # đường cũ vẫn chạy
    assert q["state"]
    assert google(new_client(), email="a@minhan.vn", callback="/api/member/auth/google/callback") == "/thanh-vien"
    with new_session() as db:
        db.scalar(select(MemberUser)).is_active = False
        db.commit()
    c = new_client()
    assert google(c, email="a@minhan.vn") == "/dang-nhap?loi=khoa"
    assert me(c)["user"] is None


def test_google_state_mismatch_and_cancel():
    c = new_client()
    assert google(c, state="gia-mao") == "/dang-nhap?loi=google-het-han"
    r = new_client().get("/api/auth/google/callback", params={"code": "x", "state": "y"}, follow_redirects=False)
    assert r.headers["location"] == "/dang-nhap?loi=google-het-han"  # không có cookie ls_goauth
    c = new_client()
    g_start(c)
    r = c.get("/api/auth/google/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert r.headers["location"] == "/dang-nhap?loi=google-huy"
    assert me(c)["user"] is None


@pytest.mark.parametrize("claims, code", [
    ({"nonce": "khac"}, "google"),
    ({"aud": "client-khac"}, "google"),
    ({"iss": "https://evil.com"}, "google"),
    ({"exp": int(time.time()) - 3600}, "google"),
    ({"email_verified": False}, "google-email"),
])
def test_google_bad_id_token(claims, code):
    c = new_client()
    assert google(c, **claims) == f"/dang-nhap?loi={code}"
    assert me(c)["user"] is None
    with new_session() as db:
        assert db.scalar(select(User.id)) is None


def test_google_token_endpoint_error():
    c = new_client()
    q = g_start(c)
    with respx.mock:
        respx.post(TOKEN_URL).respond(400, json={"error": "invalid_grant"})
        r = c.get("/api/auth/google/callback", params={"code": "x", "state": q["state"]}, follow_redirects=False)
    assert r.headers["location"] == "/dang-nhap?loi=google"


# ================================================================== API cũ vẫn tạo đúng tài khoản dùng chung


def test_legacy_member_registration_creates_user(client):
    register(client)
    with new_session() as db:
        u = db.scalar(select(User))
        assert u.email == "a@minhan.vn" and u.password_hash and u.member.company.tax_code == "0101234567"
        assert db.scalar(select(Company.source)) == "landing"


def test_legacy_registration_cannot_claim_google_account(client):
    google(new_client(), email="a@minhan.vn")
    r = client.post("/api/registrations", json=valid_form())
    assert r.status_code == 409 and "email" in r.json()["fields"]


def test_expired_codes_are_cleaned():
    from app.worker import cleanup_task

    google(new_client())
    with new_session() as db:
        u = db.scalar(select(User))
        db.add(UserCode(user_id=u.id, purpose="reset_password", code_hash="x", email=u.email, expires_at=utcnow() - timedelta(days=2)))
        db.add(UserSession(token_hash="y", user_id=u.id, expires_at=utcnow() - timedelta(minutes=1)))
        db.commit()
    cleanup_task()
    with new_session() as db:
        assert db.scalar(select(UserCode.id)) is None and db.scalar(select(UserSession.id).where(UserSession.token_hash == "y")) is None
