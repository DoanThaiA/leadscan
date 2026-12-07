"""Vé sự kiện đã thanh toán → tặng tài khoản thành viên LeadScan (mật khẩu = mã đăng ký) + điểm ví = tiền vé."""

import pytest
from conftest import MEMBER_PW, register
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_events import REGS, event, make_event, ocr_key, order, r2, registration, tickets  # noqa: F401 (ocr_key, r2: fixture)

from app import db as dbmod
from app.models import Company, MemberUser, WalletTransaction
from app.models_auth import User
from app.models_events import EventRegistration
from app.services import event_membership


@pytest.fixture
def mails(monkeypatch):
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr("app.services.notify.send_mail", lambda cfg, subject, body, to=None, **kw: sent.append((to, subject, body)) or True)
    return sent


def _reg(client, slug, **over) -> dict:
    r = client.post(f"/api/events/{slug}/register", json=registration(**over))
    assert r.status_code == 200, r.text
    return r.json()


def _rid(code: str) -> int:
    with dbmod.new_session() as db:
        return db.scalar(select(EventRegistration.id).where(EventRegistration.code == code))


def _pay(admin, code: str) -> dict:
    r = admin.patch(f"{REGS}/{_rid(code)}", json={"status": "paid"})
    assert r.status_code == 200, r.text
    return r.json()


def _company(email: str) -> Company | None:
    with dbmod.new_session() as db:
        m = db.scalar(select(MemberUser).where(MemberUser.email == email.lower()))
        if not m:
            return None
        c = db.get(Company, m.company_id)
        db.expunge(c)
        return c


def _txs(company_id: int) -> list[tuple[str, int]]:
    with dbmod.new_session() as db:
        return [(t.kind, t.amount) for t in db.scalars(select(WalletTransaction).where(WalletTransaction.company_id == company_id).order_by(WalletTransaction.id))]


def _login(email: str, password: str) -> int:
    from app.main import app

    return TestClient(app).post("/api/member/auth/login", json={"email": email, "password": password}).status_code


def test_thanh_toan_xong_thi_tao_tai_khoan_thanh_vien_va_cong_diem(admin, client, mails):
    e = make_event(admin)
    assert e["grant_membership"] is True  # sự kiện LeadScan: mặc định bật
    d = _reg(client, e["slug"])
    assert _company("binh@gmail.com") is None  # chưa thanh toán → chưa tặng

    out = _pay(admin, d["code"])
    c = _company("binh@gmail.com")
    assert c and c.points_balance == 500000 and c.topup_total == 500000 and c.status == "active"
    assert c.membership_expires_at and c.source == "event" and c.tax_key == f"EV{d['code']}" and c.name == "Công ty TNHH Minh An"
    assert _txs(c.id) == [("event", 500000)]
    assert out["member"]["granted"] and out["member"]["new_account"] and out["member"]["points"] == 500000
    assert out["member"]["needs_tax_code"] is True

    assert _login("binh@gmail.com", d["code"]) == 200  # mật khẩu = mã đăng ký
    confirm = [m for m in mails if m[0] == "binh@gmail.com" and "Đã xác nhận" in m[1]]
    assert confirm and f"Mật khẩu        : {d['code']}" in confirm[0][2] and "500.000 điểm" in confirm[0][2]


def test_goi_lai_nhieu_lan_chi_cong_mot_lan(admin, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    assert event_membership.grant_by_id(_rid(d["code"])) == "already"
    admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "paid", "note": "lưu lại"})
    assert _txs(_company("binh@gmail.com").id) == [("event", 500000)]


def test_email_da_la_thanh_vien_thi_giu_mat_khau_va_cong_vao_doanh_nghiep_cu(admin, client, mails):
    cid = register(client, email="binh@gmail.com")
    before = _company("binh@gmail.com")
    e = make_event(admin)
    d = _reg(client, e["slug"], items=order(member=1, guest=2))  # 500k + 2 × 600k
    out = _pay(admin, d["code"])

    c = _company("binh@gmail.com")
    assert c.id == cid and c.points_balance == before.points_balance + 1_700_000
    assert out["member"]["new_account"] is False
    assert _login("binh@gmail.com", d["code"]) == 401 and _login("binh@gmail.com", MEMBER_PW) == 200
    with dbmod.new_session() as db:
        assert db.scalar(select(func.count()).select_from(Company)) == 1
    body = next(m[2] for m in mails if m[0] == "binh@gmail.com" and "Đã xác nhận" in m[1])
    assert "Mật khẩu" not in body and "đăng nhập bằng mật khẩu bạn đang dùng" in body


def test_ve_mien_phi_van_tang_tai_khoan_thanh_vien_0_diem(admin, client):
    e = make_event(admin, ticket_types=tickets(0, 0))
    d = _reg(client, e["slug"])
    assert d["status"] == "paid"
    c = _company("binh@gmail.com")
    assert c and c.points_balance == 0 and c.membership_expires_at and c.status == "active"
    assert _login("binh@gmail.com", d["code"]) == 200


def test_su_kien_tat_hoac_cong_doi_tac_thi_khong_tang(admin, client):
    e = make_event(admin, grant_membership=False)
    d = _reg(client, e["slug"])
    out = _pay(admin, d["code"])
    assert out["member"] is None and _company("binh@gmail.com") is None

    c89 = admin.post("/api/admin/events", json={**event(title="Sự kiện c89"), "site": "c89"}).json()
    assert c89["grant_membership"] is False  # cổng đối tác: mặc định tắt


def test_huy_ve_thu_hoi_diem_va_xac_nhan_lai_khong_gia_han_lan_nua(admin, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    until = _company("binh@gmail.com").membership_expires_at

    out = admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "cancelled"}).json()
    c = _company("binh@gmail.com")
    assert c.points_balance == 0 and c.topup_total == 0 and out["member"]["granted"] is False
    assert _txs(c.id) == [("event", 500000), ("event", -500000)]

    _pay(admin, d["code"])
    c = _company("binh@gmail.com")
    assert c.points_balance == 500000 and c.membership_expires_at == until


def test_thu_hoi_khi_da_tieu_bot_diem_thi_ghi_chu_cho_admin(admin, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    from app.services import wallet

    with dbmod.new_session() as db:
        c = wallet.lock_company(db, _company("binh@gmail.com").id)
        wallet.post(db, c, -300000, "purchase", "mua phiếu")
        db.commit()
    out = admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "new"}).json()
    assert _company("binh@gmail.com").points_balance == 0
    assert "thiếu 300.000 điểm" in out["member_note"]


def test_xoa_dang_ky_da_thanh_toan_thu_hoi_diem(admin, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    assert admin.delete(f"{REGS}/{_rid(d['code'])}").status_code == 204
    assert _company("binh@gmail.com").points_balance == 0


def test_mst_hop_le_chua_ai_dung_thi_gan_vao_doanh_nghiep(admin, client):
    e = make_event(admin)
    d = _reg(client, e["slug"], tax_code="0109 876 543")
    _pay(admin, d["code"])
    c = _company("binh@gmail.com")
    assert c.tax_code == "0109876543" and c.tax_key == "0109876543"


def test_mst_da_thuoc_doanh_nghiep_khac_thi_khong_tu_gop(admin, client):
    register(client, email="khac@minhan.vn")  # MST 0101234567
    e = make_event(admin)
    d = _reg(client, e["slug"], tax_code="0101234567")
    out = _pay(admin, d["code"])
    c = _company("binh@gmail.com")
    assert c.tax_key == f"EV{d['code']}" and "MST 0101234567" in out["member_note"]
    assert _company("khac@minhan.vn").id != c.id


def test_mst_sai_dinh_dang_bao_loi_tren_form(admin, client):
    e = make_event(admin)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(tax_code="123"))
    assert r.status_code == 422 and "tax_code" in r.json()["fields"]


def test_thanh_vien_tu_bo_sung_mst_khi_dang_dung_ma_tam(admin, client):
    from app.main import app

    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    m = TestClient(app)
    assert m.post("/api/member/auth/login", json={"email": "binh@gmail.com", "password": d["code"]}).status_code == 200
    p = m.get("/api/member/profile").json()
    assert p["tax_code_editable"] is True and p["tax_code"] == ""

    base = {**p, "industries": ["Dệt may & da giày"], "company_size": "10–49 nhân sự", "province": "Hà Nội", "contact_name": "Trần Thị Bình"}
    assert m.put("/api/member/profile", json={**base, "tax_code": "12"}).status_code == 422
    out = m.put("/api/member/profile", json={**base, "tax_code": "0105555555"})
    assert out.status_code == 200, out.text
    assert out.json()["profile"]["tax_code"] == "0105555555" and out.json()["profile"]["tax_code_editable"] is False
    m.put("/api/member/profile", json={**base, "tax_code": "0106666666"})  # đã có MST thật → không tự đổi được nữa
    assert _company("binh@gmail.com").tax_code == "0105555555"


def test_tai_khoan_bi_khoa_thi_khong_tang_va_ghi_chu(admin, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    with dbmod.new_session() as db:
        db.add(User(email="binh@gmail.com", full_name="Bình", status="locked"))
        db.commit()
    out = _pay(admin, d["code"])
    assert out["member"] is None and "bị khoá" in out["member_note"]


def test_lenh_chay_bu_cho_dang_ky_da_thanh_toan_truoc_day(admin, client, mails, capsys):
    from app import cli

    e = make_event(admin, grant_membership=False)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    assert _company("binh@gmail.com") is None

    assert cli.main(["event-members", "--event", e["slug"]]) == 1  # sự kiện đang tắt
    admin.put(f"/api/admin/events/{e['id']}", json={**{k: v for k, v in e.items() if k in event()}, "grant_membership": True})
    assert cli.main(["event-members"]) == 0  # chạy thử
    assert "Tổng: 1 đăng ký, 500.000 điểm — chờ duyệt" in capsys.readouterr().out and _company("binh@gmail.com") is None

    mails.clear()
    assert cli.main(["event-members", "--apply"]) == 0
    c = _company("binh@gmail.com")
    assert c and c.points_balance == 0 and c.membership_expires_at  # tài khoản có ngay, điểm chờ duyệt
    assert any("Tài khoản thành viên tặng kèm vé" in m[1] and d["code"] in m[2] and "đối soát" in m[2] for m in mails)

    out = admin.post(f"{REGS}/{_rid(d['code'])}/approve-points")
    assert out.status_code == 200 and out.json()["member"]["points"] == 500000
    assert _company("binh@gmail.com").points_balance == 500000
    assert admin.post(f"{REGS}/{_rid(d['code'])}/approve-points").status_code == 409  # không duyệt 2 lần
    assert cli.main(["event-members", "--apply"]) == 0 and _company("binh@gmail.com").points_balance == 500000


def test_lenh_chay_bu_approve_by_cong_luon(admin, client, mails):
    from app import cli

    e = make_event(admin, grant_membership=False)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    admin.put(f"/api/admin/events/{e['id']}", json={**{k: v for k, v in e.items() if k in event()}, "grant_membership": True})
    assert cli.main(["event-members", "--apply", "--approve-by", "khong-co@leadscan.vn"]) == 1
    assert cli.main(["event-members", "--apply", "--approve-by", "admin@leadscan.vn"]) == 0
    assert _company("binh@gmail.com").points_balance == 500000


def test_lenh_chay_bu_email_loi_thi_bao_loi_va_lan_sau_gui_lai(admin, client, monkeypatch):
    from app import cli

    e = make_event(admin, grant_membership=False)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    admin.put(f"/api/admin/events/{e['id']}", json={**{k: v for k, v in e.items() if k in event()}, "grant_membership": True})

    monkeypatch.setattr("app.services.notify.send_mail", lambda *a, **k: False)
    assert cli.main(["event-members", "--apply"]) == 1  # tặng được nhưng email lỗi → mã thoát 1
    assert _company("binh@gmail.com") is not None

    sent = []
    monkeypatch.setattr("app.services.notify.send_mail", lambda cfg, subject, body, to=None, **k: sent.append(to) or True)
    assert cli.main(["event-members", "--apply"]) == 0
    assert sent == ["binh@gmail.com"]
    assert cli.main(["event-members", "--apply"]) == 0 and sent == ["binh@gmail.com"]  # đã gửi → không gửi lại
    with dbmod.new_session() as db:
        assert db.get(EventRegistration, _rid(d["code"])).member_mail_sent_at


def test_ocr_khop_thi_tang_tai_khoan_nhung_diem_cho_duyet(admin, client, r2, ocr_key, mails):
    import respx
    from test_events import OCR_URL, PNG, b64, ocr_reply

    e = make_event(admin)
    d = _reg(client, e["slug"])
    with respx.mock:
        respx.post(OCR_URL).mock(return_value=ocr_reply(f"500,000d  {d['code']}"))
        assert client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")}).json()["status"] == "paid"
    c = _company("binh@gmail.com")
    assert c and c.points_balance == 0 and c.membership_expires_at and _txs(c.id) == []
    assert _login("binh@gmail.com", d["code"]) == 200
    reg = admin.get(f"{REGS}/{_rid(d['code'])}").json()
    assert reg["member"]["points_due"] == 500000 and reg["member"]["points"] == 0
    body = next(m[2] for m in mails if m[0] == "binh@gmail.com" and "Đã xác nhận" in m[1])
    assert "cộng sau khi LeadScan đối soát" in body

    admin.post(f"{REGS}/{_rid(d['code'])}/approve-points")
    assert _company("binh@gmail.com").points_balance == 500000


def test_nhan_vien_khong_co_quyen_duyet_tien_xac_nhan_thi_diem_cho_duyet(admin, staff, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    out = staff.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "paid"})
    assert out.status_code == 200 and out.json()["member"]["points_due"] == 500000
    assert _company("binh@gmail.com").points_balance == 0
    assert staff.post(f"{REGS}/{_rid(d['code'])}/approve-points").status_code == 403
    assert admin.post(f"{REGS}/{_rid(d['code'])}/approve-points").status_code == 200
    assert _company("binh@gmail.com").points_balance == 500000


def test_huy_khi_diem_con_cho_duyet_thi_khong_dong_vao_vi(admin, staff, client):
    e = make_event(admin)
    d = _reg(client, e["slug"])
    staff.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "paid"})
    out = admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "cancelled"}).json()
    c = _company("binh@gmail.com")
    assert c.points_balance == 0 and _txs(c.id) == [] and out["member"]["points_due"] == 0


def test_xac_nhan_lai_sau_thu_hoi_thieu_chi_cong_bu_phan_da_thu(admin, client):
    from app.services import wallet

    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    with dbmod.new_session() as db:
        c = wallet.lock_company(db, _company("binh@gmail.com").id)
        wallet.post(db, c, -300000, "purchase", "mua phiếu")
        db.commit()
    admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "cancelled"})  # thu được 200k, thiếu 300k
    assert _company("binh@gmail.com").points_balance == 0

    _pay(admin, d["code"])
    assert _company("binh@gmail.com").points_balance == 200000  # không phải 500k
    admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "cancelled"})  # huỷ lần nữa: thu hết 200k, thiếu lại 300k
    out = admin.get(f"{REGS}/{_rid(d['code'])}").json()
    assert _company("binh@gmail.com").points_balance == 0 and out["member"]["short"] == 300000


def test_thu_hoi_hai_lan_voi_du_lieu_cu_khong_tru_hai_lan(admin, client):
    """Phiên A đọc đăng ký trước, phiên B thu hồi xong; phiên A thu hồi tiếp trên bản đọc cũ → không trừ lần 2."""
    from app.services import wallet

    e = make_event(admin)
    d = _reg(client, e["slug"])
    _pay(admin, d["code"])
    cid = _company("binh@gmail.com").id
    with dbmod.new_session() as db:
        c = wallet.lock_company(db, cid)
        wallet.post(db, c, 300000, "adjust", "điểm có sẵn")
        db.commit()
    rid = _rid(d["code"])
    a = dbmod.new_session()
    try:
        stale = a.get(EventRegistration, rid)
        assert stale.member_granted_at
        with dbmod.new_session() as b:
            event_membership.revoke(b, b.get(EventRegistration, rid), reason="phiên B")
            b.commit()
        event_membership.revoke(a, stale, reason="phiên A")
        a.commit()
    finally:
        a.close()
    assert _company("binh@gmail.com").points_balance == 300000


def test_cap_tai_khoan_loi_thi_chua_gui_email_va_thu_lai(admin, client, mails, monkeypatch):
    from app.worker import deliver_event_paid

    e = make_event(admin)
    d = _reg(client, e["slug"])
    real = event_membership.grant
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        raise RuntimeError("DB tạm lỗi")

    monkeypatch.setattr(event_membership, "grant", flaky)
    admin.patch(f"{REGS}/{_rid(d['code'])}", json={"status": "paid"})
    assert calls["n"] and _company("binh@gmail.com") is None
    assert not [m for m in mails if m[0] == "binh@gmail.com" and "Đã xác nhận" in m[1]]  # chưa gửi khi thiếu tài khoản

    monkeypatch.setattr(event_membership, "grant", real)
    assert deliver_event_paid(_rid(d["code"]), False) is True  # lần thử lại: cấp xong rồi mới gửi
    assert _company("binh@gmail.com") is not None
    body = next(m[2] for m in mails if m[0] == "binh@gmail.com" and "Đã xác nhận" in m[1])
    assert f"Mật khẩu        : {d['code']}" in body
    with dbmod.new_session() as db:
        assert db.get(EventRegistration, _rid(d["code"])).member_mail_sent_at
