"""Lịch phiên EPC, điểm danh, giới hạn dự thử và tạm hoãn."""

from datetime import timedelta

from sqlalchemy import select

from app.db import new_session, utcnow
from app.models_epc_members import EpcAccount
from app.routes import epc_meetings
from app.security import hash_password
from app.services.events import now_vn, today_vn
from tests.test_epc import ADM, PUB, apps, form, seat
from tests.test_epc_members import MEMBER, PASSWORD
from tests.test_event_sites import epc_admin  # noqa: F401


def _account(client, admin, meeting_seat, **over):
    assert client.post(f"{PUB}/applications", json=form(seat_id=meeting_seat, **over)).status_code == 200
    aid = apps(admin)["items"][0]["id"]
    approved = admin.patch(f"{ADM}/applications/{aid}", json={"status": "approved"})
    assert approved.status_code == 200, approved.text
    mid = approved.json()["member_id"]
    with new_session() as db:
        a = db.scalar(select(EpcAccount).where(EpcAccount.member_id == mid))
        a.password_hash = hash_password(PASSWORD)
        a.activated_at = utcnow()
        db.commit()
        return a.id, a.email


def test_phien_nha_may_diem_danh_khach_va_tam_hoan(client, epc_admin, monkeypatch):
    chapter_id, factory_seat = seat(epc_admin)
    another_chapter, other_seat = seat(epc_admin)
    a, email = _account(client, epc_admin, factory_seat)
    _account(client, epc_admin, other_seat, email="member2@test.invalid", phone="0901234567", company="Công ty khác")
    assert client.post(f"{MEMBER}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    assert client.put(f"{MEMBER}/profile", json={"representatives": [{"name": "Đại diện EPC"}]}).status_code == 200

    # Khoá thời điểm theo lịch Việt Nam để ba phiên luôn rơi trong cùng một tháng.
    starts = (now_vn().replace(day=1, hour=14, minute=0, second=0, microsecond=0) + timedelta(days=35)).replace(day=3)
    regular = {"chapter_id": chapter_id, "kind": "regular", "title": "Kết nối định kỳ", "venue": "Hà Nội",
               "starts_at": starts.isoformat()}
    fixed = epc_admin.post(f"{ADM}/meetings", json=regular)
    assert fixed.status_code == 201, fixed.text
    other = epc_admin.post(f"{ADM}/meetings", json=regular | {"chapter_id": another_chapter}).json()
    factory = epc_admin.post(f"{ADM}/meetings", json=regular | {
        "kind": "factory", "host_id": a, "title": "Đăng cai tại nhà máy", "starts_at": (starts + timedelta(days=7)).isoformat(),
    }).json()
    assert "checkin_key" in factory
    assert epc_admin.post(f"{ADM}/meetings", json=regular | {"starts_at": (starts + timedelta(days=14)).isoformat()}).status_code == 409
    assert client.get(f"{MEMBER}/meetings/{other['id']}").status_code == 404
    response = client.get(f"{MEMBER}/meetings/{factory['id']}")
    assert response.json()["checkin_key"] is None
    assert client.put(f"{MEMBER}/meetings/{factory['id']}/attendance", json={"slot": 1}).json()["role"] == "representative"

    guest = {"company": "Nhà máy được mời", "name": "Người dự thử", "email": "guest@test.invalid", "industry": "Nhựa"}
    invited = client.post(f"{MEMBER}/meetings/{factory['id']}/guests", json=guest)
    assert invited.status_code == 201, invited.text
    token = invited.json()["path"].split("#ma=")[1]
    assert client.post(f"{PUB}/meeting-invitation/confirm", json={"email": "someone@test.invalid", "token": token}).status_code == 404
    assert client.post(f"{PUB}/meeting-invitation/confirm", json={"email": guest["email"], "token": token}).status_code == 200
    assert client.post(f"{MEMBER}/meetings/{factory['id']}/guests", json=guest).status_code == 409

    pause_start = today_vn() + timedelta(days=20)
    pause = {"chapter_id": chapter_id, "kind": "seasonal", "description": "Mùa cao điểm", "starts_on": pause_start.isoformat(),
             "ends_on": (pause_start + timedelta(days=41)).isoformat()}
    request = client.post(f"{MEMBER}/meeting-requests", json=pause)
    assert request.status_code == 201, request.text
    assert client.post(f"{MEMBER}/meeting-requests", json=pause).status_code == 409
    assert epc_admin.patch(f"{ADM}/meeting-requests/{request.json()['id']}", json={"status": "approved"}).status_code == 200

    code = {"token": factory["checkin_key"]}
    assert client.post(f"{MEMBER}/checkin", json=code).status_code == 409
    monkeypatch.setattr(epc_meetings, "now_vn", lambda: starts + timedelta(days=7, minutes=1))
    joined = client.post(f"{MEMBER}/checkin", json=code).json()
    assert joined["attendance"]["attendee"] == "Đại diện EPC"
    assert client.post(f"{MEMBER}/checkin", json=code | {"action": "out"}).json()["attendance"]["checked_out_at"]
    roster = epc_admin.get(f"{ADM}/meetings/{factory['id']}/roster").json()
    guest_id = roster["guests"][0]["id"]
    assert epc_admin.post(f"{ADM}/meetings/{factory['id']}/guests/{guest_id}/checkin").status_code == 204
