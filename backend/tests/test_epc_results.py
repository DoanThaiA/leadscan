"""Xét kết quả, công bố có đồng ý, NDA hai bên và chốt điểm cuối kỳ."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.events import today_vn
from tests.test_epc import ADM, PUB, seat
from tests.test_epc_meetings import _account
from tests.test_epc_members import MEMBER, PASSWORD
from tests.test_event_sites import epc_admin  # noqa: F401


def test_ket_qua_cam_ket_hai_ben_va_bang_diem(client, epc_admin):
    cid, sid = seat(epc_admin)
    s2 = epc_admin.post(f"{ADM}/seats", json={"chapter_id": cid, "vsic": "1811", "name": "In ấn"}).json()["id"]
    _, sender = _account(client, epc_admin, sid)
    target, receiver = _account(client, epc_admin, s2, company="Nhà máy khác", email="b@test.invalid", phone="0901223444")
    other = TestClient(app)
    assert client.post(f"{MEMBER}/auth/login", json={"email": sender, "password": PASSWORD}).status_code == 200
    assert other.post(f"{MEMBER}/auth/login", json={"email": receiver, "password": PASSWORD}).status_code == 200
    payload = {"chapter_id": cid, "recipient_id": target, "title": "Đơn hàng bảo mật", "category": "sale",
               "contact": "Công ty đặt hàng", "description": "10.000 đơn vị", "temperature": "hot", "privacy": "secret", "consent": True}
    referral = client.post(f"{MEMBER}/referrals", json=payload).json()
    rid = referral["id"]
    doc = {"chapter_id": cid, "title": "NDA nhà máy", "version": "1", "privacy": "secret", "content": "Nội dung cấp Mật",
           "terms": "Hai bên chỉ dùng thông tin cho mục đích kết nối.", "referral_id": rid}
    created = epc_admin.post(f"{ADM}/documents", json=doc)
    assert created.status_code == 201, created.text
    did = created.json()["id"]
    assert other.post(f"{MEMBER}/documents/{did}/open").status_code == 403
    sign = {"version": "1", "name": "Đại diện doanh nghiệp", "accept": True}
    assert other.post(f"{MEMBER}/documents/{did}/sign", json=sign | {"version": "0"}).status_code == 422
    assert other.post(f"{MEMBER}/documents/{did}/sign", json=sign).status_code == 200
    assert other.post(f"{MEMBER}/documents/{did}/open").status_code == 403
    assert client.post(f"{MEMBER}/documents/{did}/sign", json=sign).status_code == 200
    assert other.post(f"{MEMBER}/documents/{did}/open").json()["content"] == doc["content"]
    assert other.get(f"{MEMBER}/referrals/{rid}").json()["contact"] == payload["contact"]
    assert other.post(f"{MEMBER}/referrals/{rid}/reply", json={"status": "successful", "response": "Đã ký đơn hàng"}).status_code == 200
    entry = {"chapter_id": cid, "referral_id": rid, "kind": "revenue", "title": "Đơn hàng tháng 12", "value": 50000000,
             "happened_on": today_vn().isoformat(), "evidence": "PO-NHA-MAY-12345", "public_consent": True,
             "story": "Đã kết nối được nhà cung ứng địa phương."}
    submitted = other.post(f"{MEMBER}/results", json=entry)
    assert submitted.status_code == 201, submitted.text
    pid = submitted.json()["id"]
    url = f"{ADM}/results/{pid}"
    verdict = {"status": "approved", "decision": "Đã đối chiếu đơn hàng."}
    assert epc_admin.patch(url, json=verdict).status_code == 409
    assert client.post(f"{MEMBER}/results/{pid}/confirm").status_code == 204
    assert epc_admin.patch(url, json=verdict).status_code == 200
    stories = client.get(f"{PUB}/stories").json()["items"]
    assert stories == [{"id": pid, "kind": "revenue", "story": entry["story"]}]
    assert other.post(f"{MEMBER}/results/{pid}/privacy").status_code == 204
    assert client.get(f"{PUB}/stories").json()["items"] == []
    current = today_vn()
    period = f"{current.year}-H{1 if current.month <= 6 else 2}"
    board = epc_admin.get(f"{ADM}/scores", params={"chapter_id": cid, "period": period})
    assert board.status_code == 200, board.text
    assert len(board.json()["items"]) == 2
    assert epc_admin.post(f"{ADM}/scores/close", json={"chapter_id": cid, "period": period, "confirm": True}).status_code == 409
