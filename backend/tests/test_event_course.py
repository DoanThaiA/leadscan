"""Loại sự kiện "Khóa học": form riêng, hạng vé ẩn, không tạo hồ sơ công ty khi bỏ trống tên doanh nghiệp,
vé 0đ không tặng thành viên, email xác nhận theo nội dung khóa học."""

from test_event_membership import _company, _pay, _rid, mails  # noqa: F401 (mails: fixture)
from test_events import EVENTS, event, make_event, order

from app import db as dbmod
from app.models import Company
from app.models_events import EventRegistration

TICKETS = [
    {"id": "hocphi", "name": "Học phí trọn gói", "price": 1640000},
    {"id": "test", "name": "Vé test", "price": 0, "hidden": True},
]


def course(**over) -> dict:
    return event(
        event_type="course",
        title="Khóa tạo trợ lý ảo cá nhân trên Zalo với Claude Pro – Cầu Giấy",
        host="",
        partner="",
        area="Cầu Giấy, Hà Nội",
        duration="1 buổi 4 tiếng",
        instructor_name="Giảng viên A",
        preparation="- Laptop có Chrome\n- Đăng ký Claude Pro",
        curriculum="- Dựng trợ lý trên Zalo",
        matching="",
        ticket_types=TICKETS,
        **over,
    )


def student(**over) -> dict:
    d = {
        "full_name": "Nguyễn Văn Học",
        "phone": "0912345679",
        "email": "hoc@gmail.com",
        "items": order(test=1),
        "prereq": True,
        "agree": True,
        "website_url": "",
        "elapsed_ms": 8000,
    }
    d.update(over)
    return d


def test_trang_khoa_hoc_an_hang_ve_an_tru_link_thu(admin, client):
    e = make_event(admin, **course())
    assert e["event_type"] == "course" and e["area"] == "Cầu Giấy, Hà Nội"
    assert [t["hidden"] for t in e["ticket_types"]] == [False, True]  # admin thấy đủ

    pub = client.get(f"/api/events/{e['slug']}").json()
    assert pub["event_type"] == "course" and pub["duration"] == "1 buổi 4 tiếng"
    assert [t["id"] for t in pub["ticket_types"]] == ["hocphi"]
    assert [t["id"] for t in client.get(f"/api/events/{e['slug']}?ve=test").json()["ticket_types"]] == ["hocphi", "test"]
    assert all(t["id"] != "test" for x in client.get("/api/events").json()["items"] for t in x["ticket_types"])


def test_form_khoa_hoc_bat_buoc_xac_nhan_khong_hoi_nhu_cau(admin, client):
    e = make_event(admin, **course())
    r = client.post(f"/api/events/{e['slug']}/register", json=student(prereq=False, agree=False))
    assert r.status_code == 422
    f = r.json()["fields"]
    assert "prereq" in f and "agree" in f and "needs" not in f

    r = client.post(f"/api/events/{e['slug']}/register", json=student(sector="Dịch vụ", claude_pro="will", wish="Tóm tắt nhóm Zalo", source="Facebook"))
    assert r.status_code == 200, r.text
    with dbmod.new_session() as db:
        reg = db.get(EventRegistration, _rid(r.json()["code"]))
        assert reg.needs == "" and reg.extra["sector"] == "Dịch vụ" and reg.extra["claude_pro"] == "will"
        assert reg.extra["prereq"].startswith("Tôi có laptop")


def test_ve_0d_an_khong_tao_cong_ty_khong_tang_thanh_vien_email_khoa_hoc(admin, client, mails):
    e = make_event(admin, **course(starts_at=None, ends_at=None))  # lớp chưa có lịch khai giảng
    with dbmod.new_session() as db:
        before = db.query(Company).count()
    r = client.post(f"/api/events/{e['slug']}/register", json=student())
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "paid"
    with dbmod.new_session() as db:
        assert db.query(Company).count() == before
        reg = db.get(EventRegistration, _rid(r.json()["code"]))
        assert reg.member_company_id is None and reg.member_granted_at is None
    mail = [m for m in mails if m[0] == "hoc@gmail.com"]
    assert mail and "[Khóa học]" in mail[0][1]
    body = mail[0][2]
    assert "Lịch khai giảng sẽ cập nhật sớm" in body and "CẦN CHUẨN BỊ" in body and "Laptop có Chrome" in body
    assert "MÃ QR CHECK-IN" in body and "LIÊN HỆ HỖ TRỢ" in body and "TÀI KHOẢN THÀNH VIÊN" not in body
    org = [m for m in mails if m[0] != "hoc@gmail.com"]
    assert not org or "NHU CẦU XÚC TIẾN" not in org[0][2]


def test_hoc_phi_da_tra_khong_ten_doanh_nghiep_thi_khong_tao_cong_ty(admin, client):
    e = make_event(admin, **course())
    r = client.post(f"/api/events/{e['slug']}/register", json=student(items=order(hocphi=1)))
    assert r.status_code == 200, r.text
    out = _pay(admin, r.json()["code"])
    assert out["member"] is None and "không điền tên doanh nghiệp" in out["member_note"]
    assert _company("hoc@gmail.com") is None


def test_hoc_phi_da_tra_co_ten_doanh_nghiep_thi_tang_thanh_vien(admin, client):
    e = make_event(admin, **course())
    r = client.post(f"/api/events/{e['slug']}/register", json=student(items=order(hocphi=1), company="Công ty Học Tốt"))
    out = _pay(admin, r.json()["code"])
    assert out["member"] and out["member"]["granted"]
    c = _company("hoc@gmail.com")
    assert c and c.name == "Công ty Học Tốt" and c.points_balance == 1640000


def test_su_kien_cu_giu_nguyen_xuc_tien_thuong_mai(admin, client):
    e = make_event(admin)
    assert e["event_type"] == "trade"
    # sửa bằng trang quản trị bản cũ (không gửi event_type) → giữ nguyên loại
    c = make_event(admin, **course(slug="lop-2"))
    body = {k: v for k, v in course(slug="lop-2").items() if k != "event_type"}
    assert admin.put(f"{EVENTS}/{c['id']}", json=body).json()["event_type"] == "course"
