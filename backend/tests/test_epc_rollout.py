"""Quyền lợi mới, quyền truy cập và những phần bổ sung theo sitemap EPC."""

from datetime import timedelta

from app.db import utcnow
from app.routes import epc_governance
from app.services.events import now_vn
from tests.test_epc import ADM, PUB, apps, form, seat
from tests.test_epc_meetings import _account
from tests.test_epc_members import MEMBER, PASSWORD
from tests.test_event_sites import epc_admin  # noqa: F401


def login(client, email):
    assert client.post(f"{MEMBER}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200


def test_dao_tao_bao_cao_nhom_va_quoc_te(client, epc_admin):
    cid, sid = seat(epc_admin)
    account, email = _account(client, epc_admin, sid)
    login(client, email)
    base = {"chapter_id": cid, "title": "Hoạt động EPC", "summary": "Mô tả công khai",
            "content": "Chi tiết chỉ dành cho hội viên"}
    start = now_vn() + timedelta(days=2)
    schedule = {"starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=3)).isoformat()}
    assert epc_admin.post(f"{ADM}/activities", json=base | schedule | {"kind": "orientation"}).status_code == 422
    report = epc_admin.post(f"{ADM}/activities", json=base | {"kind": "report"})
    assert report.status_code == 201, report.text
    rid = report.json()["id"]
    assert client.get(f"{PUB}/activities?kind=report").json()["items"] == []
    assert epc_admin.post(f"{ADM}/activities/{rid}/publish").status_code == 204
    assert "content" not in client.get(f"{PUB}/activities?kind=report").json()["items"][0]
    assert client.get(f"{MEMBER}/activities?kind=report").json()["items"][0]["content"] == base["content"]

    group = epc_admin.post(f"{ADM}/activities", json=base | {"kind": "group"}).json()["id"]
    assert epc_admin.post(f"{ADM}/activities/{group}/publish").status_code == 204
    messages = f"{MEMBER}/activities/{group}/messages"
    assert client.get(messages).status_code == 403
    assert client.post(f"{MEMBER}/activities/{group}/enrol").status_code == 204
    assert client.post(messages, json={"message": "Hỏi về chuỗi cung ứng"}).status_code == 201
    assert client.get(messages).json()["items"][0]["message"] == "Hỏi về chuỗi cung ứng"
    assert epc_admin.post(f"{ADM}/activities/{group}/complete/{account}").status_code == 204

    partner = epc_admin.post(f"{ADM}/international-partners", json={
        "chapter_id": cid, "company": "Partner Singapore", "country": "Singapore", "registration": "SG-001",
        "representative": "Alex Nguyen", "references": "Giới thiệu từ hiệp hội", "screening": "Hồ sơ đã đối chiếu",
    })
    assert partner.status_code == 201, partner.text
    pid = partner.json()["id"]
    session = base | schedule | {"kind": "international", "language": "vi-en", "partner_id": pid}
    assert epc_admin.post(f"{ADM}/activities", json=session).status_code == 422
    assert epc_admin.patch(f"{ADM}/international-partners/{pid}", json={"status": "approved"}).status_code == 200
    activity = epc_admin.post(f"{ADM}/activities", json=session)
    assert activity.status_code == 201, activity.text
    path = f"{ADM}/activities/{activity.json()['id']}"
    assert epc_admin.post(f"{path}/publish").status_code == 204
    assert client.get(f"{PUB}/activities?kind=international").json()["items"][0]["language"] == "vi-en"
    assert epc_admin.patch(f"{ADM}/international-partners/{pid}", json={"status": "rejected"}).status_code == 409
    assert epc_admin.post(f"{path}/unpublish").status_code == 204
    assert epc_admin.patch(f"{ADM}/international-partners/{pid}", json={"status": "rejected"}).status_code == 200


def test_bieu_quyet_va_khieu_nai(client, epc_admin, monkeypatch):
    cid, sid = seat(epc_admin)
    account, email = _account(client, epc_admin, sid)
    login(client, email)
    now = utcnow()
    ballot = epc_admin.post(f"{ADM}/ballots", json={
        "chapter_id": cid, "kind": "vote", "title": "Kế hoạch kỳ tới", "description": "Thông qua kế hoạch",
        "options": ["Đồng ý", "Không đồng ý"], "closes_at": (now + timedelta(days=1)).isoformat() + "Z",
    })
    assert ballot.status_code == 201, ballot.text
    bid = ballot.json()["id"]
    assert epc_admin.post(f"{ADM}/ballots/{bid}/open").status_code == 204
    vote = f"{MEMBER}/ballots/{bid}/vote"
    assert client.post(vote, json={"choice": 0}).status_code == 204
    assert client.post(vote, json={"choice": 0}).status_code == 204
    assert client.post(vote, json={"choice": 1}).status_code == 409
    assert epc_admin.get(f"{ADM}/ballots").json()["items"][0]["counts"] == {}
    monkeypatch.setattr(epc_governance, "utcnow", lambda: now + timedelta(days=2))
    assert epc_admin.post(f"{ADM}/ballots/{bid}/close").status_code == 204
    assert epc_admin.get(f"{ADM}/ballots").json()["items"][0]["counts"] == {"0": 1}

    case = epc_admin.post(f"{ADM}/cases", json={
        "chapter_id": cid, "account_id": account, "title": "Yêu cầu giải trình", "text": "Giải trình chuyên cần",
    })
    assert case.status_code == 201, case.text
    issue = case.json()["id"]
    assert client.get(f"{MEMBER}/notifications").json()["items"][0]["href"] == "/thanh-vien/khieu-nai"
    decision = {"text": "Ghi nhận giải trình"}
    assert epc_admin.post(f"{ADM}/cases/{issue}/decision", json=decision).status_code == 409
    assert client.post(f"{MEMBER}/cases/{issue}/statement", json=decision).status_code == 200
    assert epc_admin.post(f"{ADM}/cases/{issue}/decision", json=decision).status_code == 200
    assert client.post(f"{MEMBER}/cases/{issue}/appeal", json={"text": "Đề nghị xem xét lại"}).status_code == 200
    assert epc_admin.post(f"{ADM}/cases/{issue}/final", json=decision).json()["status"] == "final"


def test_co_hoi_an_danh_va_danh_sach_cho(client, epc_admin):
    cid, sid = seat(epc_admin)
    _, email = _account(client, epc_admin, sid)
    incumbent = apps(epc_admin)["items"][0]
    login(client, email)
    need = client.post(f"{MEMBER}/needs", json={
        "chapter_id": cid, "kind": "buy", "title": "Nhu cầu nội bộ", "industry": "Nhựa", "description": "Thông tin nội bộ",
        "public_summary": "Tìm nhà cung cấp hạt nhựa tái chế.",
    })
    assert need.status_code == 201, need.text
    assert client.get(f"{PUB}/opportunities").json()["items"] == []
    assert epc_admin.patch(f"{ADM}/public-opportunities/{need.json()['id']}", json={"approved": True}).status_code == 204
    assert client.get(f"{PUB}/opportunities").json()["items"] == [{"kind": "buy", "summary": "Tìm nhà cung cấp hạt nhựa tái chế."}]
    assert client.post(f"{MEMBER}/needs/{need.json()['id']}/close").status_code == 204
    assert client.get(f"{PUB}/opportunities").json()["items"] == []

    waiting = client.post(f"{PUB}/applications", json=form(seat_id=sid, waiting_for_seat=True, company="Nhựa B",
                                                           phone="0909876543", email="another@test.invalid"))
    assert waiting.status_code == 200, waiting.text
    record = apps(epc_admin, waitlist=True)["items"][0]
    assert record["due_at"] is None and record["waiting_for_seat"]
    url = f"{ADM}/applications/{record['id']}"
    assert epc_admin.patch(url, json={"status": "reviewing"}).status_code == 409
    assert epc_admin.get(f"{ADM}/overview").json()["applications"] == 0
    closed = epc_admin.post(f"{ADM}/applications/{incumbent['id']}/end-membership", json={
        "decision_ref": "EPC-QD-001", "public_note": "Hội viên đã xin thôi sinh hoạt.",
    })
    assert closed.status_code == 200 and closed.json()["status"] == "ended", closed.text
    assert client.get(f"{MEMBER}/needs").status_code == 401
    advance = epc_admin.patch(url, json={"status": "reviewing"})
    assert advance.status_code == 200, advance.text
    assert advance.json()["due_at"] and not advance.json()["waiting_for_seat"]
    assert epc_admin.get(f"{ADM}/overview").json()["applications"] == 1
