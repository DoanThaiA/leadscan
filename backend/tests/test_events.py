"""Sự kiện: admin tạo trang sự kiện, khách đăng ký → QR thanh toán → nộp ảnh chuyển khoản, OCR đối soát."""

import base64
import io

import httpx
import pytest
import respx
from PIL import Image

from app import db as dbmod
from app.config import get_settings
from app.models_events import EventRegistration
from app.services import storage

EVENTS = "/api/admin/events"
REGS = "/api/admin/event-registrations"
OCR_URL = "https://api.ocr.space/parse/image"

PDF = b"%PDF-1.4\n% profile\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def tickets(member: int, guest: int) -> list[dict]:
    return [
        {"id": "member", "name": "Thành viên CLB", "price": member},
        {"id": "guest", "name": "Khách mời ngoài CLB", "price": guest},
    ]


def order(**qty: int) -> list[dict]:
    """order(member=2, guest=1) → danh sách vé form gửi lên."""
    return [{"id": k, "qty": n} for k, n in qty.items()]


def event(**over) -> dict:
    d = {
        "title": "Business Matching CLB CEO1989 × Coolmate",
        "status": "published",
        "subtitle": "Từ nội lực đến tăng trưởng",
        "summary": "Giao lưu, chia sẻ và kết nối hợp tác.",
        "host": "CLB CEO1989",
        "partner": "Coolmate",
        "starts_at": "2026-12-02T14:00:00",
        "ends_at": "2026-12-02T20:30:00",
        "venue": "Văn phòng Coolmate",
        "address": "Tòa nhà BMM, Km2 Phùng Hưng, Hà Đông, Hà Nội",
        "deadline": "2099-12-01",  # còn hạn đăng ký dù ngày chạy test đã qua ngày sự kiện
        "intro": "## Tinh thần\n- Chia sẻ thật",
        "agenda": "- 14:30 đón khách",
        "matching": "## Coolmate cần\n- Xưởng may",
        "ticket_types": tickets(500000, 600000),
        "bank_bin": "970418",
        "bank_name": "BIDV",
        "account_no": "12010001234567",
        "account_name": "CLB CEO1989",
        "contact_name": "Mr Phúc",
        "contact_phone": "0909802998",
    }
    d.update(over)
    return d


def registration(**over) -> dict:
    d = {
        "full_name": "Trần Thị Bình",
        "phone": "0912 345 678",
        "email": "Binh@Gmail.com",
        "company": "Công ty TNHH Minh An",
        "position": "Giám đốc",
        "items": order(member=1),
        "needs": "Cung cấp vải dệt kim cho Coolmate, muốn mua đồng phục.",
        "website_url": "",
        "elapsed_ms": 8000,
    }
    d.update(over)
    return d


def b64(data: bytes, name: str) -> dict:
    return {"name": name, "data": base64.b64encode(data).decode()}


@pytest.fixture
def r2():
    st = storage.MemoryStorage()
    storage.set_backend(st)
    yield st
    storage.set_backend(None)


@pytest.fixture
def ocr_key(monkeypatch):
    monkeypatch.setenv("OCR_SPACE_API_KEY", "ocr-test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def ocr_reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"IsErroredOnProcessing": False, "ParsedResults": [{"ParsedText": text}]})


def make_event(admin, **over) -> dict:
    r = admin.post(EVENTS, json=event(**over))
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------ trang sự kiện


def test_admin_tao_su_kien_va_trang_cong_khai(admin, client):
    e = make_event(admin)
    assert e["slug"] == "business-matching-clb-ceo1989-coolmate"

    pub = client.get(f"/api/events/{e['slug']}")
    assert pub.status_code == 200
    d = pub.json()
    assert d["is_open"] is True and d["ticket_types"][1]["price"] == 600000 and d["payment_ready"] is True
    assert "bank_bin" not in d and "notify_email" not in d  # không lộ cấu hình thu tiền

    lst = client.get("/api/events").json()["items"]
    assert [x["slug"] for x in lst] == [e["slug"]]


def test_ban_nhap_khong_hien_tren_trang_cong_khai(admin, client):
    e = make_event(admin, status="draft")
    assert client.get("/api/events").json()["items"] == []
    assert client.get(f"/api/events/{e['slug']}").status_code == 404


def test_het_han_dang_ky_thi_khong_nhan_dang_ky(admin, client):
    e = make_event(admin, deadline="2020-01-01")
    assert client.get(f"/api/events/{e['slug']}").json()["is_open"] is False
    r = client.post(f"/api/events/{e['slug']}/register", json=registration())
    assert r.status_code == 410


# ------------------------------------------------------------------ hạng vé tự tạo


def test_admin_tu_tao_hang_ve_va_khach_dang_ky_theo_gia_do(admin, client):
    e = make_event(
        admin,
        ticket_types=[
            {"name": "  Vé người  CLB ", "price": 500000},
            {"name": "Vé người ngoài", "price": 700000},
            {"name": "Vé buổi chiều", "price": 300000, "note": "14:00 – 17:00"},
        ],
    )
    types = client.get(f"/api/events/{e['slug']}").json()["ticket_types"]
    assert [(t["name"], t["price"]) for t in types] == [("Vé người CLB", 500000), ("Vé người ngoài", 700000), ("Vé buổi chiều", 300000)]
    assert len({t["id"] for t in types}) == 3 and types[2]["note"] == "14:00 – 17:00"

    afternoon = types[2]["id"]
    # trình duyệt gửi kèm số tiền cũng bị bỏ qua: phí lấy theo hạng vé trên máy chủ
    chosen = [{"id": afternoon, "qty": 1, "price": 1}]
    d = client.post(f"/api/events/{e['slug']}/register", json=registration(items=chosen, amount=1)).json()
    assert d["amount"] == 300000 and d["ticket_summary"] == "1 × Vé buổi chiều" and "300000" in d["payment"]["qr_payload"]
    assert admin.get(REGS, params={"q": "buổi chiều"}).json()["items"][0]["items"][0]["id"] == afternoon


def test_sua_hoac_xoa_hang_ve_khong_doi_dang_ky_da_nhan(admin, client):
    e = make_event(admin)
    d = _register(client, e["slug"])
    new_types = [{"id": "guest", "name": "Vé người ngoài", "price": 900000}, {"name": "Vé buổi chiều", "price": 0}]
    r = admin.put(f"{EVENTS}/{e['id']}", json=event(ticket_types=new_types))
    assert r.status_code == 200, r.text
    assert r.json()["ticket_types"][0]["id"] == "guest"  # đổi tên / giá vẫn giữ id

    state = client.get(f"/api/events/registrations/{d['code']}").json()
    assert state["ticket_summary"] == "1 × Thành viên CLB" and state["amount"] == 500000

    # hạng đã xoá thì không đăng ký được nữa
    gone = client.post(f"/api/events/{e['slug']}/register", json=registration(email="m@x.vn"))
    assert gone.status_code == 422 and "items" in gone.json()["fields"]


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"id": "khong-co", "qty": 1}],
        [{"id": "member", "qty": 1}, {"id": "khong-co", "qty": 1}],
        [{"id": "member", "qty": 0}],
        [{"id": "member", "qty": -2}],
        [{"id": "member", "qty": 1.5}],
        [{"id": "member", "qty": 1}, {"id": "member", "qty": 1}],
        [{"id": "member", "qty": 30}, {"id": "guest", "qty": 21}],
    ],
)
def test_don_ve_khong_hop_le_bi_tu_choi(admin, client, items):
    e = make_event(admin)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(items=items))
    assert r.status_code == 422 and "items" in r.json()["fields"], r.text
    with dbmod.new_session() as db:
        assert db.query(EventRegistration).count() == 0


def test_thieu_danh_sach_ve_bi_tu_choi(admin, client):
    e = make_event(admin)
    body = registration()
    del body["items"]
    r = client.post(f"/api/events/{e['slug']}/register", json=body)
    assert r.status_code == 422 and r.json()["fields"]["items"] == "Vui lòng chọn ít nhất 1 vé."


def test_mua_nhieu_loai_ve_voi_so_luong(admin, client):
    e = make_event(admin, ticket_total=100)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(items=order(guest=3, member=2)))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["amount"] == 2 * 500000 + 3 * 600000 and d["quantity"] == 5
    # theo thứ tự hạng vé của sự kiện, không theo thứ tự trình duyệt gửi
    assert d["ticket_summary"] == "2 × Thành viên CLB, 3 × Khách mời ngoài CLB"
    assert d["items"][0] == {"id": "member", "name": "Thành viên CLB", "price": 500000, "qty": 2}
    assert "2800000" in d["payment"]["qr_payload"]

    # số chỗ tính theo số vé, không theo số đơn
    t = client.get(f"/api/events/{e['slug']}").json()["tickets"]
    assert t["registered"] == 5 and t["remaining"] == 95
    lst = admin.get(REGS).json()
    assert lst["total"] == 1 and lst["tickets"] == 5
    admin.patch(f"{REGS}/{lst['items'][0]['id']}", json={"status": "cancelled"})
    assert admin.get(REGS).json()["tickets"] == 0
    assert client.get(f"/api/events/{e['slug']}").json()["tickets"]["remaining"] == 100


@respx.mock
def test_ocr_doi_soat_theo_tong_tien_cua_don(admin, client, r2, ocr_key):
    e = make_event(admin)
    d = client.post(f"/api/events/{e['slug']}/register", json=registration(items=order(member=3))).json()
    respx.post(OCR_URL).mock(return_value=ocr_reply(f"500.000 VND {d['code']}"))  # mới chuyển tiền 1 vé
    url = f"/api/events/registrations/{d['code']}/proof"
    assert client.post(url, json={"image": b64(PNG, "a.png")}).json()["status"] == "review"
    respx.post(OCR_URL).mock(return_value=ocr_reply(f"1.500.000 VND {d['code']}"))
    assert client.post(url, json={"image": b64(PNG, "b.png")}).json()["status"] == "paid"


def test_khong_dat_qua_so_ve_con_lai(admin, client):
    e = make_event(admin, ticket_total=5, tickets_sold=2)
    url = f"/api/events/{e['slug']}/register"
    r = client.post(url, json=registration(items=order(member=2, guest=2)))
    assert r.status_code == 422 and "Chỉ còn 3 vé" in r.json()["fields"]["items"]
    assert client.post(url, json=registration(items=order(member=2, guest=1))).status_code == 200
    assert client.get(f"/api/events/{e['slug']}").json()["tickets"]["sold_out"] is True


def test_tong_tien_qua_lon_bi_tu_choi(admin, client):
    e = make_event(admin, ticket_types=tickets(1_000_000_000, 0))
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(items=order(member=3)))
    assert r.status_code == 422 and "items" in r.json()["fields"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ticket_types", []),
        ("ticket_types", [{"name": "Vé A", "price": 1}, {"name": "vé a", "price": 2}]),
        ("ticket_types.0.name", [{"name": "  ", "price": 1}]),
        ("ticket_types.0.price", [{"name": "Vé", "price": -1}]),
    ],
)
def test_hang_ve_khong_hop_le_bi_tu_choi(admin, field, value):
    r = admin.post(EVENTS, json=event(ticket_types=value))
    assert r.status_code == 422 and field in r.json()["fields"], r.text


def test_thieu_hang_ve_thi_khong_luu(admin):
    body = event()
    del body["ticket_types"]  # trang quản trị bản cũ còn mở không được lỡ tay xoá hạng vé
    assert admin.post(EVENTS, json=body).status_code == 422


# ------------------------------------------------------------------ ảnh bìa / poster


@pytest.mark.parametrize(
    "cover",
    ["/su-kien/ceo1989-coolmate-poster.webp", "https://leadscan.net/su-kien/poster.webp", "/api/jobs/covers/" + "a" * 32 + ".webp"],
)
def test_dan_duong_dan_anh_bia_hop_le_thi_luu_duoc(admin, cover):
    e = admin.post(EVENTS, json=event(cover_image=cover)).json()
    assert e["cover_image"] == cover
    e = admin.put(f"{EVENTS}/{e['id']}", json={**event(), "cover_image": "  " + cover + " "}).json()
    assert e["cover_image"] == cover


@pytest.mark.parametrize("cover", ["/su-kien/ten anh.webp", "/su-kien/../.env", "khong-phai-duong-dan", "//evil/x.webp"])
def test_duong_dan_anh_bia_sai_bao_loi_dung_o(admin, cover):
    r = admin.post(EVENTS, json=event(cover_image=cover))
    assert r.status_code == 422 and "đúng định dạng" in r.json()["fields"]["cover_image"], r.text


def test_tai_anh_bia_su_kien_len_r2(admin, r2):
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buf, "PNG")
    png = buf.getvalue()
    init = admin.post(f"{EVENTS}/covers/init", json={"filename": "Poster.PNG", "size": len(png)}).json()
    r2.put_bytes(f"job-covers/upload/{init['upload_id']}", png, "image/png")  # thay cho trình duyệt PUT lên R2
    done = admin.post(f"{EVENTS}/covers/{init['upload_id']}/complete").json()
    assert done["url"].startswith("/api/jobs/covers/") and done["url"].endswith(".webp")
    assert admin.post(EVENTS, json=event(cover_image=done["url"])).json()["cover_image"] == done["url"]


def test_noi_dung_soan_thao_html_duoc_loc_khi_luu_va_hien_thi(admin, client):
    html = '<h2>Giới thiệu</h2><p onclick="x">Chữ <b>đậm</b></p><script>alert(1)</script><img src="/api/jobs/covers/a.webp" onerror="x">'
    e = admin.post(EVENTS, json=event(intro=html, agenda="- 14:30 đón khách")).json()
    want = '<h3>Giới thiệu</h3><p>Chữ <strong>đậm</strong></p><img src="/api/jobs/covers/a.webp" alt="">'
    assert e["intro"] == want
    assert e["agenda"] == "- 14:30 đón khách"  # nội dung kiểu cũ giữ nguyên
    pub = client.get(f"/api/events/{e['slug']}").json()
    assert pub["intro"] == want and "<script" not in pub["intro"]


def test_tai_anh_bia_khi_chua_cau_hinh_r2_bao_loi_ro_rang(admin):
    r = admin.post(f"{EVENTS}/covers/init", json={"filename": "poster.webp", "size": 100})
    assert r.status_code == 503 and "R2" in r.json()["detail"]


# ------------------------------------------------------------------ đăng ký + QR


def test_dang_ky_tra_ve_ma_va_qr_vietqr(admin, client):
    e = make_event(admin)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration())
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] and d["status"] == "new" and d["amount"] == 500000
    assert d["code"].startswith("SK") and d["payment"]["transfer_content"] == d["code"]
    qr = d["payment"]["qr_payload"]
    assert qr.startswith("000201") and "12010001234567" in qr and "500000" in qr and d["code"] in qr

    # khách mời ngoài CLB đóng mức phí khác
    g = client.post(f"/api/events/{e['slug']}/register", json=registration(items=order(guest=1), email="k@x.vn")).json()
    assert g["amount"] == 600000


def test_dang_ky_thieu_nhu_cau_bao_loi_tung_o(admin, client):
    e = make_event(admin)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(needs="ngắn", phone="123"))
    assert r.status_code == 422
    fields = r.json()["fields"]
    assert "needs" in fields and "phone" in fields


def test_mien_phi_thi_xac_nhan_luon(admin, client):
    e = make_event(admin, ticket_types=tickets(0, 0))
    d = client.post(f"/api/events/{e['slug']}/register", json=registration()).json()
    assert d["status"] == "paid" and d["payment"]["qr_payload"] == ""


def test_dinh_kem_profile_pdf_luu_len_r2(admin, client, r2):
    e = make_event(admin)
    d = client.post(
        f"/api/events/{e['slug']}/register",
        json=registration(profile_file=b64(PDF, "Profile Minh An.pdf")),
    ).json()
    assert d["has_profile"] is True
    with dbmod.new_session() as db:
        reg = db.query(EventRegistration).one()
    assert reg.profile_key.startswith("SUKIEN/profile/") and reg.profile_mime == "application/pdf"
    assert r2.objects[reg.profile_key][0] == PDF

    # admin tải được profile (link ký sẵn)
    assert admin.get(f"{REGS}/{reg.id}/profile", follow_redirects=False).status_code == 302


def test_profile_khong_phai_pdf_bi_tu_choi(admin, client, r2):
    e = make_event(admin)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(profile_file=b64(PNG, "anh.pdf")))
    assert r.status_code == 422 and "profile_file" in r.json()["fields"]


def test_honeypot_va_gui_qua_nhanh(admin, client):
    e = make_event(admin)
    assert client.post(f"/api/events/{e['slug']}/register", json=registration(website_url="bot")).json() == {"ok": True, "code": ""}
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(elapsed_ms=100))
    assert r.status_code == 429
    with dbmod.new_session() as db:
        assert db.query(EventRegistration).count() == 0


# ------------------------------------------------------------------ ảnh chuyển khoản + OCR


def _register(client, slug) -> dict:
    return client.post(f"/api/events/{slug}/register", json=registration()).json()


@respx.mock
def test_ocr_khop_ma_va_so_tien_thi_tu_xac_nhan(admin, client, r2, ocr_key):
    e = make_event(admin)
    d = _register(client, e["slug"])
    route = respx.post(OCR_URL).mock(return_value=ocr_reply(f"Chuyen tien thanh cong\n500.000 VND\nNoi dung: {d['code']}"))

    r = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "bien lai.png")})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "paid" and out["ocr_status"] == "matched" and out["paid_at"]
    assert route.called
    with dbmod.new_session() as db:
        reg = db.query(EventRegistration).one()
    assert reg.proof_key.startswith("SUKIEN/thanh-toan/") and reg.ocr_amount == 500000
    assert reg.ocr_checks == {"code": True, "amount": True, "account": False}


@respx.mock
def test_ocr_sai_so_tien_thi_cho_doi_soat(admin, client, r2, ocr_key):
    e = make_event(admin)
    d = _register(client, e["slug"])
    respx.post(OCR_URL).mock(return_value=ocr_reply(f"100.000 VND {d['code']}"))
    out = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")}).json()
    assert out["status"] == "review" and out["ocr_status"] == "mismatch" and "500.000" in out["ocr_message"]


@respx.mock
def test_ocr_khong_doc_duoc_chu(admin, client, r2, ocr_key):
    e = make_event(admin)
    d = _register(client, e["slug"])
    respx.post(OCR_URL).mock(return_value=ocr_reply("   "))
    out = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")}).json()
    assert out["status"] == "review" and out["ocr_status"] == "unreadable"


def test_chua_cau_hinh_ocr_thi_cho_doi_soat_thu_cong(admin, client, r2):
    e = make_event(admin)
    d = _register(client, e["slug"])
    out = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")}).json()
    assert out["status"] == "review" and out["ocr_status"] == "off"


def test_anh_sai_dinh_dang_bi_tu_choi(admin, client, r2):
    e = make_event(admin)
    d = _register(client, e["slug"])
    r = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PDF, "a.png")})
    assert r.status_code == 422 and "image" in r.json()["fields"]


@respx.mock
def test_da_thanh_toan_thi_khong_nhan_them_anh(admin, client, r2, ocr_key):
    e = make_event(admin)
    d = _register(client, e["slug"])
    respx.post(OCR_URL).mock(return_value=ocr_reply(f"500000 {d['code']}"))
    client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")})
    again = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "b.png")})
    assert again.status_code == 409


def test_tra_cuu_dang_ky_theo_ma(admin, client):
    e = make_event(admin)
    d = _register(client, e["slug"])
    out = client.get(f"/api/events/registrations/{d['code'].lower()}").json()
    assert out["code"] == d["code"] and out["payment"]["amount"] == 500000
    # ai đoán trúng mã cũng không lấy được email / SĐT đầy đủ
    assert out["email"] == "b***@gmail.com" and "phone" not in out and "needs" not in out
    assert client.get("/api/events/registrations/SKZZZZZZ").status_code == 404


# ------------------------------------------------------------------ quản trị đăng ký


def test_admin_xem_loc_va_xac_nhan_thu_cong(admin, client, r2):
    e = make_event(admin)
    d = _register(client, e["slug"])
    client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")})

    lst = admin.get(REGS).json()
    assert lst["total"] == 1 and lst["counts"]["review"] == 1
    item = lst["items"][0]
    assert item["needs"].startswith("Cung cấp vải") and item["company"] == "Công ty TNHH Minh An"
    assert item["event_slug"] == e["slug"] and item["proof_filename"] == "a.png"

    rid = item["id"]
    assert admin.get(f"{REGS}/{rid}/proof", follow_redirects=False).status_code == 302
    upd = admin.patch(f"{REGS}/{rid}", json={"status": "paid", "note": "Đã đối chiếu sao kê"}).json()
    assert upd["status"] == "paid" and upd["paid_at"] and upd["note"] == "Đã đối chiếu sao kê"
    assert admin.get(REGS).json()["revenue"] == 500000


@respx.mock
def test_admin_doc_lai_anh_bang_ocr(admin, client, r2, ocr_key):
    e = make_event(admin)
    d = _register(client, e["slug"])
    respx.post(OCR_URL).mock(return_value=ocr_reply("mo qua"))
    client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")})
    rid = admin.get(REGS).json()["items"][0]["id"]

    respx.post(OCR_URL).mock(return_value=ocr_reply(f"500,000d  {d['code']}"))
    out = admin.post(f"{REGS}/{rid}/recheck").json()
    assert out["status"] == "paid" and out["ocr_status"] == "matched"


def test_xoa_dang_ky_xoa_luon_tep_tren_r2(admin, client, r2):
    e = make_event(admin)
    client.post(f"/api/events/{e['slug']}/register", json=registration(profile_file=b64(PDF, "p.pdf")))
    rid = admin.get(REGS).json()["items"][0]["id"]
    assert admin.delete(f"{REGS}/{rid}").status_code == 204
    assert r2.objects == {}


def test_danh_sach_su_kien_cua_admin_dem_dang_ky(admin, client):
    e = make_event(admin)
    _register(client, e["slug"])
    row = admin.get(EVENTS).json()["items"][0]
    assert row["registrations"] == 1 and row["paid"] == 0 and row["ticket_types"][0]["price"] == 500000


def test_khach_khong_vao_duoc_api_quan_tri(client):
    assert client.get(REGS).status_code == 401
    assert client.get(EVENTS).status_code == 401


# ------------------------------------------------------------------ tệp lớn (tới 20 MB)


def test_profile_gan_20mb_van_nhan(admin, client, r2):
    e = make_event(admin)
    big = PDF + b"0" * (19 * 1024 * 1024)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(profile_file=b64(big, "to.pdf")))
    assert r.status_code == 200, r.text
    assert client.get(f"/api/events/{e['slug']}").json()["profile_max_mb"] == 20


def test_profile_qua_20mb_bao_loi_ro(admin, client, r2):
    e = make_event(admin)
    big = PDF + b"0" * (20 * 1024 * 1024)
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(profile_file=b64(big, "to.pdf")))
    assert r.status_code in (413, 422) and "20 MB" in r.json()["fields"]["profile_file"]


@respx.mock
def test_anh_lon_duoc_thu_nho_truoc_khi_ocr(admin, client, r2, ocr_key):
    buf = io.BytesIO()
    Image.effect_noise((1600, 2400), 90).convert("RGB").save(buf, "PNG")
    original = buf.getvalue()
    assert len(original) > 1024 * 1024

    e = make_event(admin)
    d = _register(client, e["slug"])
    route = respx.post(OCR_URL).mock(return_value=ocr_reply(f"500.000 {d['code']}"))
    out = client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(original, "to.png")}).json()
    assert out["status"] == "paid"
    assert len(route.calls[0].request.content) < 1100 * 1024  # bản gửi OCR đã nhỏ lại
    with dbmod.new_session() as db:
        reg = db.query(EventRegistration).one()
    assert r2.objects[reg.proof_key][0] == original  # ảnh lưu trên R2 giữ nguyên


# ------------------------------------------------------------------ tổng số vé · đã đăng ký · còn lại


def test_so_ve_con_lai_hien_tren_trang_cong_khai(admin, client):
    e = make_event(admin, ticket_total=100, tickets_sold=30)
    d = client.get(f"/api/events/{e['slug']}").json()
    assert d["tickets"] == {"total": 100, "registered": 30, "remaining": 70, "sold_out": False}
    assert "tickets_sold" not in d  # không lộ số bán ngoài form riêng

    _register(client, e["slug"])
    d = client.get(f"/api/events/{e['slug']}").json()
    assert d["tickets"]["registered"] == 31 and d["tickets"]["remaining"] == 69
    assert client.get("/api/events").json()["items"][0]["tickets"]["remaining"] == 69

    row = admin.get(EVENTS).json()["items"][0]["tickets"]
    assert row["web"] == 1 and row["offline"] == 30


def test_het_ve_thi_dong_form(admin, client):
    e = make_event(admin, ticket_total=2, tickets_sold=1)
    assert client.post(f"/api/events/{e['slug']}/register", json=registration()).status_code == 200
    d = client.get(f"/api/events/{e['slug']}").json()
    assert d["tickets"]["sold_out"] is True and d["is_open"] is False
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(email="k@x.vn"))
    assert r.status_code == 410 and "hết vé" in r.json()["message"]


def test_dang_ky_bi_huy_tra_lai_cho(admin, client):
    e = make_event(admin, ticket_total=1)
    _register(client, e["slug"])
    rid = admin.get(REGS).json()["items"][0]["id"]
    admin.patch(f"{REGS}/{rid}", json={"status": "cancelled"})
    assert client.get(f"/api/events/{e['slug']}").json()["tickets"]["remaining"] == 1


def test_khong_dat_tong_ve_la_khong_gioi_han(admin, client):
    e = make_event(admin)
    t = client.get(f"/api/events/{e['slug']}").json()["tickets"]
    assert t["total"] is None and t["remaining"] is None and t["sold_out"] is False

# ------------------------------------------------------------------ email cho khách: không trùng, admin xác nhận cũng báo

RESEND = "https://api.resend.com/emails"
BTC = "btc@ceo1989.vn"


@pytest.fixture
def mail(monkeypatch):
    monkeypatch.setenv("LEADSCAN_RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("LEADSCAN_EVENT_EMAIL", BTC)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _mails(route) -> list[tuple[str, str]]:
    import json

    return [(b["to"][0], b["subject"]) for b in (json.loads(c.request.content) for c in route.calls)]


def _guest(route) -> list[str]:
    return [s for to, s in _mails(route) if to != BTC]


def _reg(db_id=None) -> EventRegistration:
    from sqlalchemy import select

    with dbmod.new_session() as db:
        return db.scalar(select(EventRegistration))


@respx.mock
def test_dang_ky_gui_khach_va_ban_to_chuc_moi_ben_1_email(admin, client, mail):
    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    d = _register(client, e["slug"])
    mails = _mails(route)
    assert len(mails) == 2 and {to for to, _ in mails} == {BTC, "binh@gmail.com"}
    assert any("Đã nhận đăng ký" in s and d["code"] in s for s in _guest(route))
    r = _reg()
    assert r.receipt_sent_at and r.email_sent_at and r.confirm_sent_at is None


def test_hop_thu_btc_loi_thi_thu_lai_khong_gui_trung_khach(admin, client, mail):
    from app.worker import deliver_event_registration

    e = make_event(admin)
    with respx.mock() as m:
        route = m.post(RESEND).mock(side_effect=lambda req: httpx.Response(500 if BTC in req.content.decode() else 200, json={"id": "x"}))
        _register(client, e["slug"])
        r = _reg()
        assert r.receipt_sent_at and r.email_sent_at is None
        assert deliver_event_registration(r.id) is False  # lần thử lại: BTC vẫn lỗi
        assert len(_guest(route)) == 1  # khách chỉ nhận 1 email

        route.mock(return_value=httpx.Response(200, json={"id": "ok"}))
        assert deliver_event_registration(r.id) is True
        assert len(_guest(route)) == 1 and _reg().email_sent_at


def test_email_khach_loi_thi_lan_sau_gui_lai(admin, client, mail):
    from app.worker import deliver_event_registration

    e = make_event(admin)
    with respx.mock() as m:
        route = m.post(RESEND).mock(side_effect=lambda req: httpx.Response(200 if BTC in req.content.decode() else 500, json={"id": "x"}))
        _register(client, e["slug"])
        r = _reg()
        assert r.email_sent_at and r.receipt_sent_at is None
        route.mock(return_value=httpx.Response(200, json={"id": "ok"}))
        assert deliver_event_registration(r.id) is True
        assert [to for to, _ in _mails(route)].count(BTC) == 1  # BTC không bị báo lại
        assert _reg().receipt_sent_at


@respx.mock
def test_nut_gui_lai_chi_gui_ban_to_chuc(admin, client, mail):
    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    _register(client, e["slug"])
    rid = admin.get(REGS).json()["items"][0]["id"]
    assert admin.post(f"{REGS}/{rid}/resend").status_code == 200
    assert len(_guest(route)) == 1 and [to for to, _ in _mails(route)].count(BTC) == 2


@respx.mock
def test_admin_xac_nhan_thu_cong_thi_bao_khach_mot_lan(admin, client, mail):
    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    _register(client, e["slug"])
    rid = admin.get(REGS).json()["items"][0]["id"]
    before = len(route.calls)
    assert admin.patch(f"{REGS}/{rid}", json={"status": "paid"}).json()["confirm_sent_at"]
    new = _mails(route)[before:]
    assert new == [("binh@gmail.com", new[0][1])]  # chỉ khách, không báo lại ban tổ chức
    # đổi qua lại trạng thái không gửi thêm
    admin.patch(f"{REGS}/{rid}", json={"status": "review"})
    admin.patch(f"{REGS}/{rid}", json={"status": "paid"})
    admin.patch(f"{REGS}/{rid}", json={"note": "ok"})
    assert len(route.calls) == before + 1


@respx.mock
def test_admin_doc_lai_ocr_khop_thi_bao_khach(admin, client, r2, ocr_key, mail):
    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    d = _register(client, e["slug"])
    respx.post(OCR_URL).mock(return_value=ocr_reply("mo qua"))
    client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")})
    rid = admin.get(REGS).json()["items"][0]["id"]
    before = len(route.calls)
    assert before == 2  # OCR không khớp → chưa gửi gì thêm

    respx.post(OCR_URL).mock(return_value=ocr_reply(f"500,000d  {d['code']}"))
    assert admin.post(f"{REGS}/{rid}/recheck").json()["status"] == "paid"
    assert [to for to, _ in _mails(route)[before:]] == ["binh@gmail.com"]


@respx.mock
def test_ocr_tu_xac_nhan_bao_ca_hai_ben(admin, client, r2, ocr_key, mail):
    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    d = _register(client, e["slug"])
    respx.post(OCR_URL).mock(return_value=ocr_reply(f"500,000d  {d['code']}"))
    client.post(f"/api/events/registrations/{d['code']}/proof", json={"image": b64(PNG, "a.png")})
    assert sorted(to for to, _ in _mails(route)[2:]) == sorted([BTC, "binh@gmail.com"])
    assert _reg().confirm_sent_at


@respx.mock
def test_mien_phi_khong_gui_them_email_xac_nhan(admin, client, mail):
    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin, ticket_types=tickets(0, 600000))
    _register(client, e["slug"])
    r = _reg()
    assert r.status == "paid" and r.confirm_sent_at and len(_guest(route)) == 1


@respx.mock
def test_email_ghi_du_tung_loai_ve(admin, client, mail):
    import json

    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    client.post(f"/api/events/{e['slug']}/register", json=registration(items=order(member=2, guest=1)))
    for m in (json.loads(c.request.content) for c in route.calls):
        assert "2 × Thành viên CLB: 1.000.000" in m["text"] and "1 × Khách mời ngoài CLB: 600.000" in m["text"]
    rid = admin.get(REGS).json()["items"][0]["id"]
    admin.patch(f"{REGS}/{rid}", json={"status": "paid"})
    paid = json.loads(route.calls[-1].request.content)
    assert "dùng chung cho cả 3 vé" in paid["text"] and "dùng chung cho cả 3 vé" in paid["html"]


# ------------------------------------------------------------------ mã QR check-in


@respx.mock
def test_email_xac_nhan_co_ma_qr_check_in(admin, client, mail):
    import json

    route = respx.post(RESEND).respond(200, json={"id": "e1"})
    e = make_event(admin)
    d = _register(client, e["slug"])
    sent = [json.loads(c.request.content) for c in route.calls]
    first = next(m for m in sent if m["to"] != [BTC])
    assert "checkin-qr" not in first["html"]  # chưa thanh toán → chưa có QR

    rid = admin.get(REGS).json()["items"][0]["id"]
    admin.patch(f"{REGS}/{rid}", json={"status": "paid"})
    mail_ = json.loads(route.calls[-1].request.content)
    assert mail_["to"] == ["binh@gmail.com"] and "Đã xác nhận tham dự" in mail_["subject"]
    qr = f"/api/events/checkin-qr/{d['code']}.png"
    assert qr in mail_["html"] and qr in mail_["text"]


def test_anh_qr_check_in_chua_link_trang_le_tan(client):
    import io

    from PIL import Image

    r = client.get("/api/events/checkin-qr/SK7KQ4MX.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).size[0] > 150
    assert client.get("/api/events/checkin-qr/abc.png").status_code == 404
    from app.services.events import checkin_url

    assert checkin_url("SK7KQ4MX").endswith("/admin/su-kien/check-in?ma=SK7KQ4MX")
    assert checkin_url("SK7KQ4MX", "c89").startswith(get_settings().c89_url.rstrip("/") + "/admin/su-kien/check-in")


def test_le_tan_tra_ma_va_check_in(admin, client):
    e = make_event(admin)
    d = _register(client, e["slug"])
    got = admin.get(f"{REGS}/by-code/{d['code'].lower()}").json()
    assert got["code"] == d["code"] and got["checked_in"] is False
    assert admin.get(f"{REGS}/by-code/SK0000000").status_code == 404

    out = admin.post(f"{REGS}/{got['id']}/check-in").json()
    assert out["checked_in"] and out["checked_in_at"] and out["already"] is False
    again = admin.post(f"{REGS}/{got['id']}/check-in").json()
    assert again["already"] is True and again["checked_in_at"] == out["checked_in_at"]
    item = admin.get(REGS).json()["items"][0]
    assert item["checked_in"] and item["checked_in_at"]

    # bỏ check-in trong trang quản trị → xoá giờ đến
    assert admin.patch(f"{REGS}/{got['id']}", json={"checked_in": False}).json()["checked_in_at"] is None


def test_dang_ky_da_huy_khong_check_in_duoc(admin, client):
    e = make_event(admin)
    _register(client, e["slug"])
    rid = admin.get(REGS).json()["items"][0]["id"]
    admin.patch(f"{REGS}/{rid}", json={"status": "cancelled"})
    assert admin.post(f"{REGS}/{rid}/check-in").status_code == 409


def test_khach_khong_check_in_duoc(client):
    assert client.get(f"{REGS}/by-code/SK7KQ4MX").status_code == 401
    assert client.post(f"{REGS}/1/check-in").status_code == 401


# ------------------------------------------------------------------ giai đoạn: sắp / đang / đã diễn ra


def test_giai_doan_su_kien():
    from datetime import date, datetime

    from app.models_events import Event
    from app.services import events as ev

    e = Event(starts_at=datetime(2026, 12, 2, 14), ends_at=datetime(2026, 12, 2, 20, 30))
    assert ev.phase(e, datetime(2026, 12, 2, 13, 59)) == "open"
    assert ev.phase(e, datetime(2026, 12, 2, 14)) == "live"
    assert ev.phase(e, datetime(2026, 12, 2, 20, 30)) == "live"
    assert ev.phase(e, datetime(2026, 12, 2, 20, 31)) == "past"
    # Không có giờ kết thúc → hết ngày bắt đầu mới tính là đã diễn ra
    e1 = Event(starts_at=datetime(2026, 12, 2, 14))
    assert ev.phase(e1, datetime(2026, 12, 2, 23, 0)) == "live" and ev.phase(e1, datetime(2026, 12, 3, 0, 1)) == "past"
    # Không có giờ bắt đầu → theo hạn đăng ký
    assert ev.phase(Event(deadline=date(2026, 12, 1)), datetime(2026, 12, 2)) == "past"
    assert ev.phase(Event(deadline=None), datetime(2026, 12, 2)) == "open"


def test_danh_sach_chia_3_nhom(admin, client):
    from datetime import datetime, timedelta

    from app.services import events as ev

    now = ev.now_vn().replace(microsecond=0)
    iso = lambda d: d.isoformat()  # noqa: E731
    past = make_event(admin, title="Đã xong", starts_at=iso(now - timedelta(days=3)), ends_at=iso(now - timedelta(days=3, hours=-4)), deadline=None)
    live = make_event(admin, title="Đang chạy", starts_at=iso(now - timedelta(hours=1)), ends_at=iso(now + timedelta(hours=3)), deadline=None)
    soon = make_event(admin, title="Sắp tới", starts_at=iso(now + timedelta(days=5)), ends_at=None, deadline=None)
    make_event(admin, title="Bị huỷ", status="closed", starts_at=iso(now + timedelta(days=9)), ends_at=None, deadline=None)

    items = client.get("/api/events").json()["items"]
    got = [(x["slug"], x["phase"], x["is_open"]) for x in items]
    assert got == [(soon["slug"], "open", True), (live["slug"], "live", False), (past["slug"], "past", False)]
    assert isinstance(datetime.fromisoformat(items[0]["starts_at"]), datetime)
