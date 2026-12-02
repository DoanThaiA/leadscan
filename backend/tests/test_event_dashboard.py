"""Dashboard công khai của sự kiện: số liệu, lịch trình, phân nhóm, check-in, không lộ thông tin liên hệ."""

import json

import pytest

from app import db as dbmod
from app.models_events import Event, EventRegistration
from app.services import event_dashboard as ed

from tests.test_events import EVENTS, REGS, make_event

MATCHING = """Hai bên gửi nhu cầu trước ngày 30/11.

## 1. Chuỗi cung ứng may mặc — đầu mối Mrs Phụng
Nhà cung cấp sản xuất (xưởng may, gia công) và nguyên liệu (vải, sợi):
- **Pháp lý** — hồ sơ đầy đủ, gọi 0909 802 998

## 2. Bán lẻ (Retail) — đầu mối Mrs Tâm
1. **Flagship**: 3 cửa hàng, 500–1.000 m²

## 3. Thị trường quốc tế — đầu mối Mrs Duyên
Đối tác logistics tại Mỹ và Đông Nam Á.

## 4. Marketing — đầu mối Ms Vân
- **KOL/KOC & Influencer Marketing** — booking

## 5. Khách hàng B2B — đầu mối Mrs Phương
Các khách hàng cần đặt hàng đồng phục, quà tặng.

## CLB CEO1989 mong muốn từ Coolmate
- Học kinh nghiệm D2C, bán lẻ, Go Global
"""

AGENDA = """## Thứ Tư, 02/12/2026
- **14:00 – 14:30** · Đón khách, check-in — lễ tân, tea-break
- **14:30 – 14:45 ** · Khai mạc: chào mừng (Chủ nhiệm CLB + MC)
- **17:30 – 18:00** · Phần 5 – Tham quan văn phòng
- **18:00** · Di chuyển đến nhà hàng
- **18:30 – 21:30** · Phần 6 – Kết nối: gắn kết

## Vai trò hai bên
- **CLB CEO1989 (Host)** — điều phối chương trình
"""


def add(event_id: int, name: str, company: str = "", needs: str = "Học tập doanh nghiệp", **over) -> int:
    with dbmod.new_session() as db:
        n = len(db.query(EventRegistration).all())
        d = dict(status="paid", phone="0912345678", email=f"bi-mat{n}@gmail.com", quantity=1, items=[], note="GHI CHU NOI BO")
        d.update(over)
        r = EventRegistration(event_id=event_id, event_title="x", site="leadscan", code=f"SKAAAA{n:02d}", full_name=name, company=company, needs=needs, **d)
        db.add(r)
        db.commit()
        return r.id


@pytest.fixture
def e(admin):
    return make_event(admin, matching=MATCHING, agenda=AGENDA, deadline=None)


def board(client, e) -> dict:
    r = client.get(f"/api/events/{e['slug']}/dashboard")
    assert r.status_code == 200, r.text
    return r.json()


def test_so_lieu_khop_du_lieu_su_kien_va_bo_don_huy(admin, client, e):
    add(e["id"], "An", "Công ty A", quantity=2)
    add(e["id"], "Bình", "Công ty B", status="new")
    huy = add(e["id"], "Chi", "Công ty C", status="cancelled", checked_in=True)
    d = board(client, e)
    assert d["participants"] == 3 == client.get(f"/api/events/{e['slug']}").json()["tickets"]["registered"]
    assert d["checked_in"] == 0 and d["checkins"] == []
    assert [c["name"] for c in d["companies"]] == ["Công ty A", "Công ty B"]
    assert huy not in {c["id"] for c in d["companies"]}


def test_check_in_hien_loi_chao_va_tang_so(admin, client, e):
    a = add(e["id"], "Nguyễn Văn An", "Công ty A", quantity=2)
    b = add(e["id"], "Trần Bình")
    assert admin.post(f"{REGS}/{a}/check-in").status_code == 200
    assert admin.post(f"{REGS}/{b}/check-in").status_code == 200
    d = board(client, e)
    assert d["checked_in"] == 3
    assert [(x["id"], x["name"], x["company"], x["qty"]) for x in d["checkins"]] == [(a, "Nguyễn Văn An", "Công ty A", 2), (b, "Trần Bình", "", 1)]
    assert all(x["at"] for x in d["checkins"])
    admin.patch(f"{REGS}/{a}", json={"checked_in": False})
    assert [x["id"] for x in board(client, e)["checkins"]] == [b]


def test_lich_trinh_doc_tu_noi_dung_su_kien(client, e):
    ag = board(client, e)["agenda"]
    assert [(x["start"][11:16], x["end"][11:16], x["title"]) for x in ag] == [
        ("14:00", "14:30", "Đón khách, check-in"),
        ("14:30", "14:45", "Khai mạc"),
        ("17:30", "18:00", "Phần 5 – Tham quan văn phòng"),
        ("18:00", "18:30", "Di chuyển đến nhà hàng"),  # không ghi giờ kết thúc → tới mốc sau
        ("18:30", "21:30", "Phần 6 – Kết nối"),
    ]
    assert ag[0]["desc"] == "lễ tân, tea-break" and ag[0]["start"].startswith("2026-12-02")


def test_su_kien_khong_co_lich_trinh_va_nhom_van_mo_duoc(admin, client):
    e = make_event(admin, title="Hội thảo nội bộ", partner="", agenda="Sẽ cập nhật", matching="", deadline=None)
    add(e["id"], "An", "Xưởng may An")
    d = board(client, e)
    assert len(d["agenda"]) == 1 and d["agenda"][0]["start"] == "2026-12-02T14:00:00"
    assert [g["key"] for g in d["groups"]] == ["other"] and d["companies"][0]["group"] == "other"


def test_nhom_va_dau_moi_lay_tu_muc_ket_noi_giao_thuong(client, e):
    gs = board(client, e)["groups"]
    assert [(g["key"], g["name"], g["contact"]) for g in gs] == [
        ("supply", "Chuỗi cung ứng may mặc", "Mrs Phụng"),
        ("retail", "Bán lẻ (Retail)", "Mrs Tâm"),
        ("intl", "Thị trường quốc tế", "Mrs Duyên"),
        ("marketing", "Marketing", "Ms Vân"),
        ("b2b", "Khách hàng B2B", "Mrs Phương"),
        ("other", "Hiệp hội & Học hỏi", ""),
    ]
    assert "0909" not in gs[0]["desc"] and "Pháp lý" in gs[0]["desc"]
    assert "Học kinh nghiệm D2C" in gs[5]["desc"]


def test_su_kien_coolmate_thieu_muc_nhom_van_du_6_nhom_va_dau_moi(admin, client):
    e = make_event(admin, matching="## 1. Marketing\n- TVC", deadline=None)
    gs = board(client, e)["groups"]
    assert [(g["key"], g["contact"]) for g in gs] == [
        ("supply", "Mrs Phụng"), ("retail", "Mrs Tâm"), ("intl", "Mrs Duyên"), ("marketing", "Ms Vân"), ("b2b", "Mrs Phương"), ("other", ""),
    ]
    assert gs[3]["desc"] == "- TVC"


def test_su_kien_khac_tu_dat_nhom(admin, client):
    e = make_event(admin, title="Kết nối y tế", partner="Bệnh viện X", matching="## 1. Thiết bị y tế — đầu mối Anh Nam\n- **Máy siêu âm**", deadline=None)
    add(e["id"], "An", "Công ty A", "Bán máy siêu âm cho bệnh viện")
    add(e["id"], "Bình", "Công ty B", "Giao lưu kết nối thôi ạ")
    d = board(client, e)
    assert [(g["name"], g["contact"]) for g in d["groups"]] == [("Thiết bị y tế", "Anh Nam"), ("Hiệp hội & Học hỏi", "")]
    assert [c["group"] for c in d["companies"]] == ["thiet-bi-y-te", "other"]


# (công ty, nhu cầu, nhóm đúng) — nhu cầu thật trong file danh sách của ban tổ chức
CASES = [
    ("Minh Dương Media", "Marketing truyền thông và đào tọa khóa học marketing ngắn hạn cho nhân viên", "marketing"),
    ("Công ty TNHH Cốc cốc", "Chúng tôi cung cấp dịch vụ tư vấn, booking và triển khai chiến dịch quảng cáo tích hợp trọn gói cho doanh nghiệp tại thị trường Việt Nam", "marketing"),
    ("WeWin Marketing", "Cung cấp dịch vụ KOL/KOC AFFILIATE", "marketing"),
    ("MCV global", "Hợp tác phát triển thị trường Mỹ", "intl"),
    ("MCV Network", "EPC- Ứng dụng AI trong doanh nghiệp", "other"),
    ("CÔNG TY CỔ PHẦN CÔNG NGHỆ VÀ NGHỆ THUẬT THỊ GIÁC", "là đơn vị tổ chức sự kiện, cung cấp thiết bị trình chiếu. Mong muốn hợp tác trong việc tổ chức sự kiện thể thao, community activation, khai trương cửa hàng, brand activation tại trung tâm thương mại.", "marketing"),
    ("Công ty TNHH công nghệ và thương mai LPT", "Chúng tôi là công ty về tmdt kết hợp các giải pháp ừng dụng AI vào mô hình kinh doanh", "other"),
    ("Công ty CP Tâm Minh Corp", "Với hơn 10 năm kinh nghiệm trong ngành may mặc, sản xuất áo sơ mi và áo Polo. Mong muốn trở thành đối tác gia công sản xuất của Coolmate, phong cách thời trang", "supply"),
    ("Túi gói hàng HVT", "HVT mong muốn trở thành nhà cung cấp túi đóng gói đơn hàng cho Coolmate. In theo nhận diện thương hiệu", "supply"),
    ("Công ty Cổ phần phát triển Năng lượng Trường Phát", "Tôi có thể cung cấp sản phẩm về năng lượng mặt trời, giải pháp tối ưu cho các doanh nghiệp, công trình...", "other"),
    ("Thái Dương Fulfillment", "Đơn vị cung cấp dịch vụ Fulfillment Warehouse tại thị trường Mỹ", "intl"),
    ("Bùi Thị Mai tuyết", "Tôi mong muốn kết nối với Quý Công ty dịch vụ Logistic trong nước và quốc tế. Có đại lý, fulfillment tại Mỹ, hệ thống chuyển phát nhanh toàn quốc", "intl"),
    ("Lương Như Ý", "Công ty mình có năng lực cung cấp dược phẩm mang tính thương mại, mong muốn tìm thêm đối tác", "other"),
    ("Công ty bảo hiểm nhân thọ Manulife Việt Nam", "Tôi có thể cung cấp các gói tạo quỹ phúc lợi cho chủ doanh nghiệp cũng như cán bộ của Coolmate qua hình thức các gói chăm sóc sức khoẻ", "other"),
    ("Văn phòng Hội Doanh nghiệp trẻ Hà Nội", "Phụ trách Xúc tiến thương mại của Hội DNT Hà Nội", "other"),
    ("Công ty TNHH Antago Việt Nam", "Học tập quy trình và phát triển của Coolmate", "other"),
    ("Phương Kim Cương", "Học tập doanh nghiệp", "other"),
    ("Công ty A", "Học hỏi kinh nghiệm D2C, bán lẻ, Go Global", "other"),
    ("Công ty B", "Cần đặt đồng phục cho 200 nhân viên", "b2b"),
    ("Công ty C", "Muốn mua quà tặng cuối năm cho khách hàng", "b2b"),
    ("Công ty D", "Cho thuê mặt bằng tại Vincom, Aeon Mall", "retail"),
    ("Công ty E", "Xưởng chuyên may đồng phục, cung cấp vải dệt kim", "supply"),
    ("Mỹ phẩm Hoa Mai", "Phân phối mỹ phẩm, muốn giao lưu với các anh chị", "other"),
]


@pytest.mark.parametrize("company,needs,want", CASES)
def test_phan_nhom_theo_nhu_cau(company, needs, want):
    gs = ed.groups(Event(title="x", partner="Coolmate", matching=MATCHING))
    assert ed.classify(gs, needs, company) == want


def test_moi_cong_ty_dung_mot_nhom_gop_dang_ky_trung_ten(client, e):
    for c, n, _ in CASES:
        add(e["id"], "Người " + c, c, n)
    add(e["id"], "Người hai", "  wewin   MARKETING ", "Booking KOL")  # cùng công ty, gõ khác hoa thường
    add(e["id"], "Cá nhân 1", "", "Học tập doanh nghiệp")
    add(e["id"], "Cá nhân 2", "Không", "Học tập doanh nghiệp")
    d = board(client, e)
    keys = {g["key"] for g in d["groups"]}
    assert len(d["companies"]) == len(CASES) + 2
    assert all(c["group"] in keys for c in d["companies"])
    assert sum(p["qty"] for c in d["companies"] for p in c["people"]) == len(CASES) + 3 == d["participants"]
    wewin = next(c for c in d["companies"] if c["name"] == "WeWin Marketing")
    assert len(wewin["people"]) == 2 and "Booking KOL" in wewin["needs"]
    assert {"Cá nhân 1", "Cá nhân 2"} <= {c["name"] for c in d["companies"]}


@pytest.mark.parametrize("s", [
    "0912345678", "0912 345 678", "0912.345.678", "(091) 234-5678", "+84 912 345 678", "84912345678", "024 3943 4843",
    "912345678", "1900 1234", "a.b@gmail.com", "ten@cong-ty.com.vn", "SKAAAA34", "0912​345678",
    "0912 – 345 – 678", "(+84)912345678", "0912,345,678", "0912/345/678",
])
def test_che_thong_tin_lien_he(s):
    out = ed.mask(f"Liên hệ {s} nhé")
    assert out == "Liên hệ ••• nhé" or ("•••" in out and not any(ch.isdigit() for ch in out)), out


@pytest.mark.parametrize("s", ["Doanh thu 1.500.000.000.000 đồng", "500–1.000 m², 180–300 m²", "từ 2024 - 2025", "300 sản phẩm/ngày, 60 công nhân", "02/12/2026 lúc 14:30", "100.000.000đ"])
def test_khong_che_nham_so_lieu(s):
    assert ed.mask(s) == s


def test_khong_lo_thong_tin_rieng_tu(client, e):
    add(e["id"], "An 0912345678", "Cty A a@b.com", "Zalo 0987 654 321, mail x@y.vn", checked_in=True)
    raw = json.dumps(board(client, e), ensure_ascii=False)
    for secret in ("0912", "0987", "654 321", "a@b.com", "x@y.vn", "bi-mat", "GHI CHU", "SKAAAA", "0909", "12010001234567"):
        assert secret not in raw, secret
    for field in ('"phone"', '"email"', '"code"', '"note"', '"amount"', '"status"', '"position"'):
        assert field not in raw, field


def test_ban_nhap_404_da_dong_van_xem_duoc_va_dung_cong(admin, client, e):
    url = f"/api/events/{e['slug']}/dashboard"
    assert client.get(url, headers={"X-LeadScan-Site": "c89"}).status_code == 404
    admin.put(f"{EVENTS}/{e['id']}", json={**{k: v for k, v in e.items() if k in ("title", "slug", "ticket_types")}, "status": "closed"})
    assert client.get(url).status_code == 200  # hết hạn / đóng đăng ký thì màn hình tại sự kiện vẫn phải chạy
    admin.put(f"{EVENTS}/{e['id']}", json={**{k: v for k, v in e.items() if k in ("title", "slug", "ticket_types")}, "status": "draft"})
    assert client.get(url).status_code == 404


def test_etag_304_khi_khong_doi(admin, client, e):
    rid = add(e["id"], "An", "Công ty A")
    url = f"/api/events/{e['slug']}/dashboard"
    tag = client.get(url).headers["etag"]
    assert client.get(url, headers={"If-None-Match": tag}).status_code == 304
    admin.post(f"{REGS}/{rid}/check-in")
    assert client.get(url, headers={"If-None-Match": tag}).status_code == 200


def test_admin_sua_tay_nhom_ca_cong_ty(admin, client, e):
    a = add(e["id"], "An", "Công ty Năng lượng", "Cung cấp điện mặt trời")
    b = add(e["id"], "Bình", "CÔNG TY NĂNG LƯỢNG", "Cung cấp pin")
    g = admin.get(f"{EVENTS}/{e['id']}/dashboard-groups").json()
    assert [x["key"] for x in g["groups"]][-1] == "other" and g["assigned"][str(a)] == {"auto": "other", "manual": ""}
    assert admin.patch(f"{REGS}/{a}", json={"board_group": "supply"}).json()["board_group"] == "supply"
    assert [c["group"] for c in board(client, e)["companies"]] == ["supply"]
    assert admin.get(f"{EVENTS}/{e['id']}/dashboard-groups").json()["assigned"][str(b)] == {"auto": "other", "manual": "supply"}
    assert admin.patch(f"{REGS}/{a}", json={"board_group": "khong-co"}).status_code == 422
    assert admin.patch(f"{REGS}/{b}", json={"board_group": ""}).status_code == 200
    assert [c["group"] for c in board(client, e)["companies"]] == ["other"]


def test_gioi_tinh_hien_tren_loi_chao(admin, client, e):
    a = add(e["id"], "Nguyễn Văn An", gender="male")
    b = add(e["id"], "Trần Thị Bình")
    assert admin.patch(f"{REGS}/{b}", json={"gender": "female"}).json()["gender"] == "female"
    assert admin.patch(f"{REGS}/{b}", json={"gender": "khac"}).status_code == 422
    for rid in (a, b):
        admin.post(f"{REGS}/{rid}/check-in")
    assert [x["gender"] for x in board(client, e)["checkins"]] == ["male", "female"]


def test_form_dang_ky_nhan_gioi_tinh():
    from pydantic import ValidationError

    from app.schemas_events import RegisterIn

    base = {"full_name": "An", "phone": "0912345678", "email": "a@b.vn", "items": [{"id": "x", "qty": 1}], "needs": "Tìm đối tác phân phối"}
    assert RegisterIn.model_validate(base).gender == ""
    assert RegisterIn.model_validate({**base, "gender": "female"}).gender == "female"
    with pytest.raises(ValidationError):
        RegisterIn.model_validate({**base, "gender": "x"})


def test_migration_dien_gioi_tinh_theo_ma_dang_ky(tmp_path, monkeypatch):
    import sqlalchemy as sa
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    url = f"sqlite:///{(tmp_path / 'mig.db').as_posix()}"
    cfg = Config()  # không nạp alembic.ini: logging.fileConfig trong env.py tắt logger của app → test chạy sau mất log
    cfg.set_main_option("script_location", str(Path(__file__).parents[1] / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    monkeypatch.setenv("LEADSCAN_DATABASE_URL", url)
    from tests.conftest import _clear_caches
    _clear_caches()
    command.upgrade(cfg, "e2a7c5d9f4b1")
    eng = sa.create_engine(url)
    with eng.begin() as c:
        for code in ("SKKAVDQT", "SKTL64XG", "SKZZZZZZ"):
            c.execute(sa.text("INSERT INTO event_registrations (event_title, site, code, status, full_name, phone, email, company, position, items, quantity, ticket_summary, needs, amount, profile_key, profile_filename, profile_mime, profile_size, proof_key, proof_filename, proof_mime, proof_size, ocr_status, ocr_text, ocr_message, ocr_tries, checked_in, board_group, note, ip, user_agent, created_at) VALUES ('x','c89',:c,'paid','n','0','e','','','[]',1,'','',0,'','','',0,'','','',0,'none','','',0,0,'','','','', '2026-12-01')"), {"c": code})
    command.upgrade(cfg, "f4c8b2e6a9d3")
    with eng.connect() as c:
        got = dict(c.execute(sa.text("SELECT code, gender FROM event_registrations")).all())
    eng.dispose()
    assert got == {"SKKAVDQT": "male", "SKTL64XG": "female", "SKZZZZZZ": ""}
