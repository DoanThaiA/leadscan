"""Mua chung yêu cầu ba nhà cung cấp và công khai hoa hồng khi đăng ký."""

from app.services.events import today_vn
from tests.test_epc import ADM, PUB, seat
from tests.test_epc_meetings import _account
from tests.test_epc_members import MEMBER, PASSWORD
from tests.test_event_sites import epc_admin  # noqa: F401


def test_mua_chung_toi_thieu_ba_nha_cung_cap(client, epc_admin):
    chapter, sid = seat(epc_admin)
    _, email = _account(client, epc_admin, sid)
    assert client.post(f"{MEMBER}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    body = {"chapter_id": chapter, "kind": "bulk", "title": "Mua chung bao bì", "summary": "Đặt số lượng theo thùng",
            "terms": "So sánh cùng quy cách và thời gian giao.", "disclosure": "EPC không thu hoa hồng.", "unit": "thùng",
            "closes_on": today_vn().isoformat()}
    res = epc_admin.post(f"{ADM}/programs", json=body)
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    url = f"{ADM}/programs/{pid}"
    assert client.get(f"{PUB}/programs", params={"kind": "bulk"}).json()["items"] == []
    assert client.get(f"{MEMBER}/programs/{pid}").status_code == 404
    quote = {"price": 20300, "offer": "Cùng quy cách thùng", "commission": "0 đồng"}
    r = epc_admin.post(f"{url}/quotes", json=quote | {"supplier": "Bao bì Việt"})
    assert r.status_code == 201, r.text
    first = r.json()["id"]
    assert epc_admin.post(f"{url}/quotes", json=quote | {"supplier": "Bao bi Viet"}).status_code == 409
    assert epc_admin.post(f"{url}/open").status_code == 409
    for supplier in ("Nhà cung cấp Bắc", "Nhà cung cấp Trung"):
        assert epc_admin.post(f"{url}/quotes", json=quote | {"supplier": supplier}).status_code == 201
    assert epc_admin.post(f"{url}/open").status_code == 204
    assert len(client.get(f"{MEMBER}/programs/{pid}").json()["quotes"]) == 3
    assert "quotes" not in client.get(f"{PUB}/programs", params={"kind": "bulk"}).json()["items"][0]
    entry = {"quote_id": first, "quantity": 150, "accept": True}
    assert client.post(f"{MEMBER}/programs/{pid}/commit", json=entry | {"accept": False}).status_code == 422
    assert client.post(f"{MEMBER}/programs/{pid}/commit", json=entry).status_code == 204
    assert epc_admin.get(url).json()["commitments"][0]["quantity"] == 150
    assert epc_admin.post(f"{url}/close").status_code == 204
    assert client.post(f"{MEMBER}/programs/{pid}/withdraw").status_code == 409
