"""Tài khoản EPC độc lập, một lần kích hoạt, công nợ, và phạm vi Chi hội."""

import re
from datetime import date

from sqlalchemy import select

from app.db import new_session
from app.models import AdminUser
from app.services import notify
from tests.conftest import make_role
from tests.test_epc import ADM, PUB, apps, form, seat
from tests.test_event_sites import EPC, _login, _user, c89_admin, epc_admin  # noqa: F401

MEMBER = f"{PUB}/member"
PASSWORD = "EPC-test-long-password"


def test_kich_hoat_ho_so_thanh_toan_va_phan_quyen(client, epc_admin, c89_admin, monkeypatch):
    outbox = []
    monkeypatch.setattr(notify, "mail_provider", lambda _: "test")
    monkeypatch.setattr(notify, "send_mail", lambda cfg, subject, body, **kw: outbox.append((subject, body, kw["to"])) is None)
    chapter_id, seat_id = seat(epc_admin)
    another_chapter, _ = seat(epc_admin)
    assert client.get(f"{MEMBER}/profile").status_code == 401
    assert client.post(f"{PUB}/applications", json=form(seat_id=seat_id)).status_code == 200
    aid = apps(epc_admin)["items"][0]["id"]
    assert epc_admin.patch(f"{ADM}/applications/{aid}", json={"status": "approved"}).status_code == 200
    body = next(body for title, body, to in outbox if "Kích hoạt" in title and to == "an@minhlong.vn")
    token = re.search(r"/kich-hoat#ma=([\w-]+)", body)[1]
    activate = {"token": token, "password": PASSWORD}
    assert client.post(f"{MEMBER}/auth/activate", json=activate).status_code == 204
    assert client.post(f"{MEMBER}/auth/activate", json=activate).status_code == 400
    profile = client.get(f"{MEMBER}/profile")
    assert profile.status_code == 200 and "no-store" in profile.headers["cache-control"]
    account_id = profile.json()["id"]
    assert [c["id"] for c in profile.json()["chapters"]] == [chapter_id]
    assert client.get("/api/member/auth/me").status_code == 401

    representatives = [{"name": f"Đại diện {n}"} for n in range(3)]
    assert client.put(f"{MEMBER}/profile", json={"representatives": representatives}).status_code == 422
    assert client.put(f"{MEMBER}/profile", json={"representatives": representatives[:2], "introduction": "Nhựa kỹ thuật"}).status_code == 200

    setup = epc_admin.get(f"{ADM}/content").json()
    settings = {"fee_bank_bin": "970436", "fee_bank_account": "0011001234567", "fee_bank_name": "CLB EPC", "founding_seats": 1}
    fee = {"account_id": account_id, "chapter_id": chapter_id, "title": "Phí kỳ đầu EPC", "amount": 12000000, "due_on": date.today().isoformat()}
    assert epc_admin.post(f"{ADM}/fees", json=fee).status_code == 409
    assert epc_admin.put(f"{ADM}/content", json=setup | settings).status_code == 200
    assert "fee_bank_account" not in client.get(PUB).json()["content"]
    created = epc_admin.post(f"{ADM}/fees", json=fee).json()
    assert created["status"] == "pending"
    assert client.get(f"{MEMBER}/fees").json()["items"][0]["qr"].startswith("000201")
    assert c89_admin.get(f"{ADM}/fees").status_code == 403

    email = "thu-ky-2a@epc.vn"
    _user(email, "epc", "staff")
    role_id = make_role("Thư ký EPC 2A", ["epc_fees.edit", "epc_apps.view"])
    with new_session() as db:
        staff = db.scalar(select(AdminUser).where(AdminUser.email == email))
        staff.role_id = role_id
        staff_id = staff.id
        db.commit()
    secretary = _login(email, EPC)
    assert secretary.get(f"{ADM}/fees").json()["items"] == []
    # hộp thư nhận đơn nhận thông tin mọi Chi hội: nhân viên Chi hội không đổi được
    content = epc_admin.get(f"{ADM}/content").json()
    assert secretary.put(f"{ADM}/content", json=content | {"notify_email": "ngoai@example.test"}).status_code in (403, 404)
    assert secretary.get(f"{ADM}/applications").json()["items"] == []
    assert epc_admin.put(f"{ADM}/staff/{staff_id}", json={"chapter_ids": [another_chapter]}).status_code == 200
    url = f"{ADM}/fees/{created['id']}/reconcile"
    transaction = {"amount": fee["amount"], "bank_reference": "VCB20261213456"}
    assert secretary.post(url, json=transaction).status_code == 404
    assert epc_admin.put(f"{ADM}/staff/{staff_id}", json={"chapter_ids": [chapter_id]}).status_code == 200
    assert len(secretary.get(f"{ADM}/applications").json()["items"]) == 1
    assert secretary.post(url, json=transaction | {"amount": 1}).status_code == 422
    assert secretary.post(url, json=transaction).json()["status"] == "paid"
    assert secretary.post(url, json=transaction).status_code == 200
    assert client.get(f"{MEMBER}/fees").json()["items"][0]["qr"] is None
    assert secretary.post(f"{ADM}/accounts/{account_id}/founding").status_code == 200
    assert epc_admin.get(f"{ADM}/fees").json()["founding_count"] == 1

    assert client.post(f"{MEMBER}/auth/logout").status_code == 204
    assert client.get(f"{MEMBER}/profile").status_code == 401
    assert client.post(f"{MEMBER}/auth/login", json={"email": "An@MinhLong.vn", "password": PASSWORD}).status_code == 200
