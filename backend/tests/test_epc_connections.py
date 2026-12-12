"""Nhu cầu, quyền xem cơ hội và phản hồi, buổi gặp 1-1 đã xác nhận."""

from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.routes.epc_connections import response_deadline
from tests.test_epc import ADM, seat
from tests.test_epc_meetings import _account
from tests.test_epc_members import MEMBER, PASSWORD
from tests.test_event_sites import epc_admin  # noqa: F401


def test_48_gio_lam_viec_qua_cuoi_tuan_va_ngay_nghi():
    start = datetime(2027, 1, 8, 8)  # Thứ Sáu, 15h tại Việt Nam.
    assert response_deadline(start, {date(2027, 1, 11)}) == datetime(2027, 1, 19, 8)


def test_ghep_cap_trao_co_hoi_va_gap_1_1(client, epc_admin):
    cid, sid = seat(epc_admin)
    second = epc_admin.post(f"{ADM}/seats", json={"chapter_id": cid, "vsic": "1811", "name": "In ấn"}).json()["id"]
    a, email_a = _account(client, epc_admin, sid)
    b, email_b = _account(client, epc_admin, second, company="Công ty in", email="in@test.invalid", phone="0901223444")
    other = TestClient(app)
    assert client.post(f"{MEMBER}/auth/login", json={"email": email_a, "password": PASSWORD}).status_code == 200
    assert other.post(f"{MEMBER}/auth/login", json={"email": email_b, "password": PASSWORD}).status_code == 200
    need = {"chapter_id": cid, "kind": "buy", "title": "Mua bao bì", "industry": "Bao bì", "description": "Tìm đối tác cung cấp bao bì"}
    assert client.post(f"{MEMBER}/needs", json=need).status_code == 201
    assert other.post(f"{MEMBER}/needs", json=need | {"kind": "sell", "title": "Bán bao bì"}).status_code == 201
    assert client.get(f"{MEMBER}/matches").json()["items"][0]["account_id"] == b
    assert client.get(f"{MEMBER}/contacts").json()["items"][0]["email"] == email_b
    info = {"chapter_id": cid, "recipient_id": b, "title": "Đơn hàng bao bì", "category": "sale", "contact": "Khách A – 0912345679",
            "description": "Đơn 1000 thùng", "temperature": "hot", "consent": True}
    response = client.post(f"{MEMBER}/referrals", json=info | {"privacy": "secret"})
    assert response.status_code == 201, response.text
    rid = response.json()["id"]
    assert other.get(f"{MEMBER}/referrals/{rid}").json()["contact"] == ""
    assert epc_admin.get(f"{ADM}/referrals").json()["items"][0]["contact"] == ""
    assert other.post(f"{MEMBER}/referrals/{rid}/reply", json={"status": "contacted", "response": "Đã nhận"}).status_code == 409
    assert other.get(f"{MEMBER}/notifications").json()["items"][0]["href"].endswith(f"/{rid}")
    rid = client.post(f"{MEMBER}/referrals", json=info).json()["id"]
    reply = {"status": "contacted", "response": "Đã liên hệ người phụ trách"}
    assert client.post(f"{MEMBER}/referrals/{rid}/reply", json=reply).status_code == 403
    assert other.post(f"{MEMBER}/referrals/{rid}/reply", json=reply).json()["first_reply_at"]
    assert client.post(f"{MEMBER}/referrals/{rid}/dispute", json={"note": "Xác nhận điều phối"}).status_code == 200
    assert epc_admin.post(f"{ADM}/referrals/{rid}/resolve", json={"note": "Đã đối chiếu hai bên"}).status_code == 200

    visit = {"chapter_id": cid, "partner_id": b, "starts_at": (datetime.now(UTC) - timedelta(hours=2)).isoformat(),
             "duration": 45, "format": "in-person", "place": "Hà Nội"}
    response = client.post(f"{MEMBER}/one-to-one", json=visit)
    assert response.status_code == 201, response.text
    mid = response.json()["id"]
    assert client.post(f"{MEMBER}/one-to-one/{mid}/respond", json={"action": "complete"}).status_code == 409
    assert other.post(f"{MEMBER}/one-to-one/{mid}/respond", json={"action": "complete"}).json()["status"] == "completed"
    assert other.get(f"{MEMBER}/one-to-one").json()["items"][0]["proposer_id"] == a
