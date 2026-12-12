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


def test_doi_tac_chi_thay_bao_gia_cua_minh_khi_dang_nhan_bao_gia(client, epc_admin):
    chapter, _ = seat(epc_admin)
    partner_seat = epc_admin.post(f"{ADM}/seats", json={"chapter_id": chapter, "kind": "partner", "name": "Bao bì công nghiệp"}).json()["id"]
    long_name = "Công ty TNHH Giải pháp Bao bì " + "Xanh " * 40  # 229 ký tự: hợp lệ ở đơn (255) nhưng dài hơn cột nhà cung cấp (180)
    _, email = _account(client, epc_admin, partner_seat, tier="partner", company=long_name.strip())
    assert client.post(f"{MEMBER}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    body = {"chapter_id": chapter, "kind": "bulk", "title": "Mua chung thùng carton", "summary": "Gom đơn theo quý",
            "terms": "Cùng quy cách.", "disclosure": "EPC không thu hoa hồng.", "unit": "thùng", "closes_on": today_vn().isoformat()}
    pid = epc_admin.post(f"{ADM}/programs", json=body).json()["id"]
    quote = {"price": 20000, "offer": "Giao trong 7 ngày", "commission": "0 đồng"}
    assert epc_admin.post(f"{ADM}/programs/{pid}/quotes", json=quote | {"supplier": "Nhà cung cấp A"}).status_code == 201
    mine = client.post(f"{MEMBER}/programs/{pid}/quote", json=quote | {"price": 19000})
    assert mine.status_code == 201, mine.text
    assert len(mine.json()["supplier"]) <= 180
    seen = client.get(f"{MEMBER}/programs/{pid}").json()["quotes"]
    assert [q["id"] for q in seen] == [mine.json()["id"]]  # không thấy giá của nhà cung cấp A
