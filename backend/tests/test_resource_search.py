"""Thư viện tài nguyên M4: tìm (có dấu / không dấu, gõ dở, từ đồng nghĩa, xếp theo độ khớp, đoạn trích không lộ phần khoá,
tìm theo nghĩa khi không ra), chỉ mục cũ được dựng lại, "Học tiếp", "Cơ hội cùng ngành"."""

from app.db import new_session
from app.resources import chunks
from tests.test_member import make_opp
from tests.test_partner import new_client
from tests.test_resources import ADM, PUB, make_resource, make_tag

LESSONS = [
    {"title": "Chuẩn bị hồ sơ năng lực", "body": "Gửi hồ sơ tiếng Anh trước buổi gặp."},
    {"title": "Qua vòng audit nhà máy", "body": "Bộ phận chất lượng kiểm tra dây chuyền, kho và quy trình truy xuất lô hàng."},
]


def search(c, q: str, **params) -> dict:
    r = c.get(PUB, params={"q": q, **params})
    assert r.status_code == 200, r.text
    return r.json()


def slugs(d: dict) -> list[str]:
    return [x["slug"] for x in d["items"]]


def test_tim_khong_dau_go_do_dong_nghia_va_xep_hang(admin, client):
    a = make_resource(admin, title="Cách bán thùng carton cho nhà máy điện tử", slug="carton", content={"lessons": LESSONS})
    b = make_resource(admin, title="Đàm phán giá với phòng mua hàng", slug="dam-phan", subtitle="Kinh nghiệm bán carton cho FDI", content={})
    make_resource(admin, title="Tuyển nhân sự kinh doanh", slug="tuyen-dung", subtitle="", summary="Phỏng vấn ứng viên.", company_name="", content={})

    assert slugs(search(client, "Carton")) == ["carton", "dam-phan"]  # khớp ở tiêu đề xếp trên khớp ở mô tả
    assert slugs(search(client, "thung carton")) == ["carton"]  # không dấu
    assert slugs(search(client, "đàm ph")) == ["dam-phan"]  # đang gõ dở
    d = search(client, "thùng giấy")  # đồng nghĩa: "thùng giấy" ≈ carton (bảng khái niệm ngành)
    assert set(slugs(d)) == {"carton", "dam-phan"} and d["mode"] == "keyword"
    assert search(client, "carton", sort="new")["total"] == 2
    # gõ có dấu phải đúng dấu; gõ không dấu khớp mọi dấu; chỉ từ cuối được khớp đầu từ
    make_resource(admin, title="Giao hàng đúng hạn cho nhà máy", slug="dung-han", subtitle="", summary="", company_name="", content={})
    make_resource(admin, title="Dùng mẫu hợp đồng có sẵn", slug="dung-mau", subtitle="", summary="", company_name="", content={})
    assert slugs(search(client, "đúng hạn")) == ["dung-han"]
    assert set(slugs(search(client, "dung"))) == {"dung-han", "dung-mau"}
    assert search(client, "giao ha dung")["mode"] == "semantic"  # "ha" không phải từ cuối → không khớp "hàng" theo từ

    # tìm trong nội dung bài học → đoạn trích có nhãn "Bài học 2"
    m = search(client, "truy xuat lo hang")["items"][0]["match"]
    assert m["label"] == "Bài học 2" and "truy xuất lô hàng" in m["text"] and m["locked"] is False
    assert a["id"] != b["id"]


def test_tim_trong_phan_khoa_khong_lo_chu(admin, client):
    make_resource(admin, title="Bán cho FDI", slug="ban-fdi", access="points", price_points=49_000, preview_lessons=1, content={"lessons": LESSONS})
    d = search(client, "dây chuyền")
    assert slugs(d) == ["ban-fdi"]
    assert d["items"][0]["match"] == {"locked": True, "section": "lesson", "label": "Bài học"}
    assert "dây chuyền" not in str(d) and "truy xuất" not in str(d)  # chỉ báo "khớp trong phần mở khoá"
    m = search(client, "hồ sơ tiếng Anh")["items"][0]["match"]  # bài 1 là bài xem trước → được trích
    assert m["locked"] is False and "hồ sơ tiếng Anh" in m["text"]


def test_tim_trong_phu_de_co_moc(admin, client):
    rid = make_resource(admin, title="Phỏng vấn giám đốc mua hàng", slug="phong-van", content={})["id"]
    srt = "1\n00:03:12,000 --> 00:03:15,000\nChúng tôi ưu tiên nhà cung cấp có chứng nhận ISO 9001.\n"
    assert admin.put(f"{ADM}/{rid}/sources/captions", json={"text": srt}).status_code == 200
    m = search(client, "iso 9001")["items"][0]["match"]
    assert m["label"] == "Phụ đề" and m["at"] == 192 and "ISO 9001" in m["text"]


def test_tim_theo_nghia_khi_khong_ra(admin, client):
    make_resource(admin, title="Bán thùng carton 5 lớp cho nhà máy", slug="carton", summary="Bao bì carton, pallet, tem nhãn cho FDI.", content={})
    make_resource(admin, title="Tuyển nhân sự kinh doanh", slug="tuyen-dung", subtitle="", summary="Phỏng vấn ứng viên.", company_name="", content={})
    d = search(client, "carton cỡ lớn xuất khẩu")  # "cỡ lớn" không có trong tài liệu nào → theo từ ra 0
    assert d["mode"] == "semantic" and slugs(d)[0] == "carton" and "tuyen-dung" not in slugs(d)
    assert search(client, "zzzz qqqq")["total"] == 0


def test_doi_ten_the_dung_lai_chi_muc(admin, client):
    tag = make_tag(admin, name="Bán cho FDI")
    make_resource(admin, title="Hồ sơ năng lực", slug="ho-so", subtitle="", summary="", company_name="", tag_ids=[tag["id"]], content={})
    assert slugs(search(client, "fdi")) == ["ho-so"]
    assert admin.put(f"/api/admin/resource-tags/{tag['id']}", json={"kind": "skill", "name": "Bán cho doanh nghiệp nước ngoài"}).status_code == 200
    with new_session() as db:
        assert chunks.reindex_stale(db) == 1
    assert slugs(search(client, "nuoc ngoai")) == ["ho-so"] and search(client, "fdi")["total"] == 0


def test_hoc_tiep_va_co_hoi_cung_nganh(admin):
    skill = make_tag(admin, name="Bán cho FDI")
    bao_bi = make_tag(admin, kind="industry", name="Bao bì")
    assert bao_bi["opp_industry_guess"] == ["Bao bì & in ấn"]
    o_to = make_tag(admin, kind="industry", name="Xe hơi", opp_industry="Ô tô & phụ tùng")  # ngành cơ hội ngoài danh mục đăng ký
    assert o_to["opp_industry"] == "Ô tô & phụ tùng"

    me = make_resource(admin, title="Bán carton cho FDI", slug="me", tag_ids=[skill["id"], bao_bi["id"]])
    make_resource(admin, title="Một video khác", slug="khac", tag_ids=[])
    make_resource(admin, title="Hồ sơ năng lực cho FDI", slug="cung-ky-nang", kind="guide", tag_ids=[skill["id"]])
    opp = make_opp(admin)
    make_opp(admin, title="Cần 5 tấn hạt nhựa PP", industry="Nhựa & cao su", buyer_name="Công ty C")
    make_opp(admin, title="Cần 2.000 lốp xe tải", industry="Ô tô & phụ tùng", buyer_name="Công ty D")
    assert "Ô tô & phụ tùng" in admin.get("/api/admin/resource-tags").json()["opp_industries"]

    d = new_client().get(f"{PUB}/me").json()
    assert d["related"][0]["slug"] == "cung-ky-nang"  # chung thẻ kỹ năng xếp trên tài liệu chỉ cùng định dạng
    assert d["opportunities"]["industries"] == ["Bao bì & in ấn"]
    assert [o["id"] for o in d["opportunities"]["items"]] == [opp] and "buyer_name" not in d["opportunities"]["items"][0]
    assert new_client().get(f"{PUB}/khac").json()["opportunities"] is None
