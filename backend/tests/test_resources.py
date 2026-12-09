"""Thư viện tài nguyên /tai-nguyen: soạn & đăng, tìm / lọc, cắt nội dung theo quyền, tải tệp, mở khoá bằng điểm, hoàn điểm."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import new_session
from app.models import WalletTransaction
from app.services import storage
from tests.conftest import make_role, register
from tests.test_member import member_client, pay_membership

PUB = "/api/resources"
ADM = "/api/admin/resources"

CONTENT = {
    "takeaways": [{"text": "Hỏi đúng người mua hàng trước khi báo giá", "at": 192}],
    "lessons": [
        {"title": "Bài 1: Tìm đúng người quyết định", "body": "Gọi phòng mua hàng.", "steps": ["Tra MST", "Gọi tổng đài"], "quote": "Bên em cần 40.000 thùng", "quote_at": 192},
        {"title": "Bài 2: Báo giá trong 24 giờ", "body": "Nhanh hơn đối thủ.", "apply": "Chuẩn bị bảng giá mẫu."},
        {"title": "Bài 3: Giao thử lô nhỏ", "body": "Giảm rủi ro cho người mua."},
    ],
    "numbers": [{"value": "40.000 thùng", "label": "nhu cầu mỗi tháng", "at": 192}],
    "caveats": ["Không hợp với hàng đặt riêng số lượng nhỏ"],
}


@pytest.fixture
def mem_storage():
    st = storage.MemoryStorage()
    storage.set_backend(st)
    yield st
    storage.set_backend(None)


def make_tag(admin, kind="skill", name="Bán cho FDI", **over) -> dict:
    r = admin.post("/api/admin/resource-tags", json={"kind": kind, "name": name, **over})
    assert r.status_code == 201, r.text
    return r.json()


def make_person(admin, name="Nguyễn Văn Bình") -> dict:
    r = admin.post("/api/admin/resource-people", json={"name": name, "title": "Giám đốc mua hàng", "company_name": "Nhà máy ABC"})
    assert r.status_code == 201, r.text
    return r.json()


def make_resource(admin, **over) -> dict:
    body = {
        "title": "Nhà máy điện tử Bắc Ninh cần 40.000 thùng carton/tháng", "kind": "video", "status": "published",
        "subtitle": "Phỏng vấn trưởng phòng mua hàng", "summary": "Cách nhà máy chọn nhà cung cấp bao bì.",
        "content": CONTENT, "youtube": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "duration_sec": 1500,
        "company_name": "Nhà máy ABC", "revenue_band": "fdi", **over,
    }
    r = admin.post(ADM, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def upload_asset(admin, st, rid: int, name="slide.pdf", data=b"%PDF-1.4 test") -> dict:
    r = admin.post(f"{ADM}/{rid}/assets/init", json={"filename": name, "size": len(data), "title": "Slide đầy đủ"})
    assert r.status_code == 201, r.text
    init = r.json()
    key = init["upload_url"].removeprefix("memory://put/").split("?")[0]
    st.put_bytes(key, data, init["content_type"])
    r = admin.post(f"{ADM}/{rid}/assets/{init['id']}/complete")
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ soạn, đăng, tìm, lọc


def test_dang_tai_lieu_tim_loc_va_chu_de(admin, client):
    skill = make_tag(admin, is_topic=True)
    industry = make_tag(admin, kind="industry", name="Bao bì & in ấn")
    person = make_person(admin)
    made = make_resource(admin, tag_ids=[skill["id"], industry["id"]], people=[{"person_id": person["id"], "role": "speaker"}])
    assert made["youtube"] == "dQw4w9WgXcQ" and made["slug"].startswith("nha-may-dien-tu-bac-ninh") and made["is_live"]
    make_resource(admin, title="Mẫu báo giá B2B cho nhà máy", kind="template", status="draft")  # nháp: không hiện

    d = client.get(PUB).json()
    assert d["total"] == 1 and d["all_total"] == 1
    card = d["items"][0]
    assert card["url"] == f"/tai-nguyen/{made['slug']}" and card["company"]["band_label"] == "Doanh nghiệp FDI"
    assert [t["slug"] for t in card["tags"]] == ["ban-cho-fdi", "bao-bi-in-an"] and card["people"][0]["name"] == "Nguyễn Văn Bình"
    assert d["facets"]["skills"] == [{"slug": "ban-cho-fdi", "name": "Bán cho FDI", "count": 1}]
    assert d["facets"]["kinds"] == [{"value": "video", "label": "Video", "count": 1}]

    # tìm không dấu, theo tên diễn giả, theo thẻ; lọc
    for q in ("thung carton", "THÙNG CARTON", "nguyen van binh", "ban cho fdi"):
        assert client.get(PUB, params={"q": q}).json()["total"] == 1, q
    assert client.get(PUB, params={"q": "xe tải"}).json()["total"] == 0
    assert client.get(PUB, params={"skill": "ban-cho-fdi", "kind": "video", "band": "fdi"}).json()["total"] == 1
    assert client.get(PUB, params={"kind": "template"}).json()["total"] == 0

    topics = client.get(f"{PUB}/topics").json()["items"]
    assert topics[0]["slug"] == "ban-cho-fdi" and topics[0]["items"][0]["url"] == card["url"]
    assert client.get(f"{PUB}/topics/ban-cho-fdi").json()["name"] == "Bán cho FDI"
    p = client.get(f"{PUB}/people/{person['slug']}").json()
    assert p["name"] == "Nguyễn Văn Bình" and len(p["items"]) == 1

    full = client.get(f"{PUB}/{made['slug']}").json()
    assert full["locked"] is False and len(full["lessons"]) == 3 and full["numbers"] and full["caveats"]
    assert full["viewer"] == {"logged_in": False, "is_member": False, "membership_active": False, "balance": None}
    assert client.get(f"{PUB}/{make_resource(admin, title='Bản nháp chưa đăng', status='draft')['slug']}").status_code == 404


def test_hen_gio_dang_slug_co_dinh_va_lich_su_ban(admin, client):
    future = make_resource(admin, title="Webinar tháng 12 về bán hàng cho FDI", published_at="2099-01-01T00:00:00Z")
    assert future["is_live"] is False and client.get(PUB).json()["total"] == 0

    r = make_resource(admin)
    body = {**r, "title": "Tiêu đề mới sau khi đăng bài", "slug": "doi-slug", "revision_note": "đổi tiêu đề"}
    out = admin.put(f"{ADM}/{r['id']}", json=body).json()
    assert out["title"] == "Tiêu đề mới sau khi đăng bài" and out["slug"] == r["slug"] and out["slug_locked"]  # slug giữ nguyên
    revs = admin.get(f"{ADM}/{r['id']}/revisions").json()["items"]
    assert [x["note"] for x in revs] == ["đổi tiêu đề"]
    assert admin.get(f"{ADM}/{r['id']}/revisions/{revs[0]['id']}").json()["title"] == r["title"]
    admin.put(f"{ADM}/{r['id']}", json=body)  # lưu lại y nguyên → không sinh thêm bản
    assert len(admin.get(f"{ADM}/{r['id']}/revisions").json()["items"]) == 1


def test_kiem_tra_du_lieu(admin):
    assert admin.post(ADM, json={"title": "Tài liệu thử nghiệm", "kind": "video", "youtube": "https://evil.com/watch?v=dQw4w9WgXcQ"}).status_code == 422
    assert admin.post(ADM, json={"title": "Tài liệu thử nghiệm", "kind": "video", "access": "points", "price_points": 500}).status_code == 422
    assert admin.post(ADM, json={"title": "Tài liệu thử nghiệm", "kind": "podcast"}).status_code == 422
    assert admin.post(ADM, json={"title": "Tài liệu thử nghiệm", "kind": "video", "tag_ids": [999]}).status_code == 422
    free = make_resource(admin, title="Tài liệu miễn phí giá bị bỏ", price_points=99_000)
    assert free["price_points"] == 0


def test_gan_bai_viet_co_san(admin, client):
    a = admin.post("/api/admin/articles", json={"title": "Cách bán hàng cho doanh nghiệp FDI", "status": "published", "body": "<p>Nội dung</p>"}).json()
    r = admin.post(f"{ADM}/from-article", json={"article_id": a["id"]})
    assert r.status_code == 201 and r.json()["kind"] == "guide" and r.json()["status"] == "draft"
    assert admin.post(f"{ADM}/from-article", json={"article_id": a["id"]}).status_code == 409
    body = {**r.json(), "status": "published"}
    assert admin.put(f"{ADM}/{r.json()['id']}", json={**body, "access": "points", "price_points": 49_000}).status_code == 422  # bài vốn miễn phí
    assert admin.put(f"{ADM}/{r.json()['id']}", json=body).status_code == 200
    assert client.get(PUB).json()["items"][0]["url"] == f"/cam-nang/{a['slug']}"
    admin.put(f"/api/admin/articles/{a['id']}", json={**a, "status": "draft"})  # bài bị gỡ → thẻ cũng ẩn
    assert client.get(PUB).json()["total"] == 0


# ------------------------------------------------------------------ quyền xem, mở khoá bằng điểm


def test_tai_lieu_tra_diem_cat_noi_dung_va_mo_khoa(admin, client):
    r = make_resource(admin, access="points", price_points=49_000, preview_lessons=1)
    url = f"{PUB}/{r['slug']}"
    guest = client.get(url).json()
    assert guest["locked"] is True and guest["lessons_total"] == 3 and [x["title"] for x in guest["lessons"]] == ["Bài 1: Tìm đúng người quyết định"]
    assert guest["numbers"] == [] and guest["caveats"] == [] and guest["takeaways"]  # ý chính luôn công khai

    assert client.post(f"{url}/unlock", json={"points": 49_000}).status_code == 401  # chưa đăng nhập
    register(client)
    m = member_client()
    res = m.post(f"{url}/unlock", json={"points": 49_000})
    assert res.status_code == 402 and "phí thành viên" in res.json()["detail"]
    pay_membership(m)
    before = m.get(url).json()["viewer"]["balance"]

    res = m.post(f"{url}/unlock", json={"points": 49_000})
    assert res.status_code == 200 and res.json()["charged"] is True and res.json()["balance"] == before - 49_000
    again = m.post(f"{url}/unlock", json={"points": 49_000}).json()
    assert again["charged"] is False and again["balance"] == before - 49_000  # bấm lại không trừ lần 2

    full = m.get(url).json()
    assert full["locked"] is False and full["unlocked"] is True and len(full["lessons"]) == 3 and full["numbers"]
    assert client.get(url).json()["locked"] is True  # người khác vẫn bị che
    with new_session() as db:
        tx = db.scalars(select(WalletTransaction).where(WalletTransaction.kind == "resource")).all()
        assert len(tx) == 1 and tx[0].amount == -49_000
    mine = m.get("/api/member/resources/unlocked").json()["items"]
    assert mine[0]["resource"]["slug"] == r["slug"] and mine[0]["points"] == 49_000

    # xoá vĩnh viễn bị chặn khi đã có người mở khoá
    assert admin.delete(f"{ADM}/{r['id']}").status_code == 409

    # hoàn điểm → mất quyền xem, mở lại trừ đúng giá mới, dùng lại dòng cũ
    uid = admin.get("/api/admin/resource-unlocks", params={"resource_id": r["id"]}).json()["items"][0]["id"]
    out = admin.post(f"/api/admin/resource-unlocks/{uid}/refund", json={"note": "khách mở nhầm"})
    assert out.status_code == 200 and out.json()["refunded"] is True
    assert admin.post(f"/api/admin/resource-unlocks/{uid}/refund", json={"note": "lần hai"}).status_code == 409
    after = m.get(url).json()
    assert after["locked"] is True and after["viewer"]["balance"] == before
    admin.put(f"{ADM}/{r['id']}", json={**r, "price_points": 60_000})
    stale = m.post(f"{url}/unlock", json={"points": 49_000})  # giá đổi sau khi người dùng đã thấy giá cũ → không trừ
    assert stale.status_code == 409 and "60.000" in stale.json()["detail"] and m.get(url).json()["viewer"]["balance"] == before
    assert m.post(f"{url}/unlock", json={"points": 60_000}).json()["balance"] == before - 60_000
    assert len(admin.get("/api/admin/resource-unlocks").json()["items"]) == 1


def test_mo_khoa_tai_lieu_mien_phi_bi_tu_choi(admin, client):
    r = make_resource(admin)
    register(client)
    m = member_client()
    pay_membership(m)
    assert m.post(f"{PUB}/{r['slug']}/unlock", json={"points": 0}).status_code == 409


def test_khong_du_diem(admin, client):
    r = make_resource(admin, access="points", price_points=99_000_000)
    register(client)
    m = member_client()
    pay_membership(m)
    res = m.post(f"{PUB}/{r['slug']}/unlock", json={"points": 99_000_000})
    assert res.status_code == 402 and "Số dư không đủ" in res.json()["detail"]


# ------------------------------------------------------------------ tệp tải về


def test_tai_tep_can_dang_nhap_va_mo_khoa(admin, client, mem_storage, monkeypatch):
    monkeypatch.setenv("LEADSCAN_RESOURCE_DOWNLOADS_PER_DAY", "2")
    from app.config import get_settings

    get_settings.cache_clear()
    free = make_resource(admin)
    paid = make_resource(admin, title="Báo cáo nhu cầu mua B2B quý 4", kind="report", access="points", price_points=49_000)
    fa = upload_asset(admin, mem_storage, free["id"])
    pa = upload_asset(admin, mem_storage, paid["id"], name="bao-cao.xlsx", data=b"PK\x03\x04 xlsx")
    assert fa["status"] == "ready" and fa["ext"] == "PDF"

    assets = client.get(f"{PUB}/{free['slug']}").json()["assets"]
    assert assets == [{"id": fa["id"], "title": "Slide đầy đủ", "filename": "slide.pdf", "ext": "PDF", "size": 13, "locked": False}]
    assert client.post(f"{PUB}/{free['slug']}/files/{fa['id']}").status_code == 401

    register(client)
    m = member_client()
    link = m.post(f"{PUB}/{free['slug']}/files/{fa['id']}")
    assert link.status_code == 200 and link.json()["url"].startswith("memory://get/RESOURCES/") and "attachment" in link.json()["url"]
    assert m.post(f"{PUB}/{free['slug']}/files/{pa['id']}").status_code == 404  # tệp của tài liệu khác
    assert m.post(f"{PUB}/{paid['slug']}/files/{pa['id']}").status_code == 402  # chưa mở khoá
    assert m.get(f"{PUB}/{paid['slug']}").json()["assets"][0]["locked"] is True

    assert m.post(f"{PUB}/{free['slug']}/files/{fa['id']}").status_code == 200
    assert m.post(f"{PUB}/{free['slug']}/files/{fa['id']}").status_code == 429  # quá lượt / ngày
    assert admin.get(f"{ADM}/{free['id']}").json()["assets"][0]["downloads"] == 2


def test_tai_len_sai_loai_va_xoa_tep(admin, mem_storage):
    r = make_resource(admin)
    assert admin.post(f"{ADM}/{r['id']}/assets/init", json={"filename": "virus.exe", "size": 10}).status_code == 400
    a = upload_asset(admin, mem_storage, r["id"])
    key = next(iter(mem_storage.objects))
    assert admin.delete(f"{ADM}/{r['id']}/assets/{a['id']}").status_code == 204
    assert key not in mem_storage.objects and admin.get(f"{ADM}/{r['id']}").json()["assets"] == []


def test_xoa_vinh_vien_tai_lieu_chua_ai_mo(admin, client, mem_storage):
    r = make_resource(admin)
    upload_asset(admin, mem_storage, r["id"])
    assert admin.delete(f"{ADM}/{r['id']}").status_code == 204
    assert mem_storage.objects == {} and client.get(f"{PUB}/{r['slug']}").status_code == 404


# ------------------------------------------------------------------ phân quyền quản trị


def test_quyen_dang_tach_khoi_quyen_soan(admin, admin_id):
    from app.main import app
    from app.models import AdminUser
    from app.security import hash_password

    role = make_role("Biên tập thư viện", ["resources.edit"])
    with new_session() as db:
        db.add(AdminUser(email="bt@leadscan.vn", full_name="Biên Tập", role="staff", role_id=role, password_hash=hash_password("matkhau-bt-123")))
        db.commit()
    c = TestClient(app)
    assert c.post("/api/admin/auth/login", json={"email": "bt@leadscan.vn", "password": "matkhau-bt-123"}).status_code == 200
    body = {"title": "Tài liệu do biên tập viên soạn", "kind": "guide"}
    assert c.post(ADM, json={**body, "status": "published"}).status_code == 403
    draft = c.post(ADM, json=body)
    assert draft.status_code == 201
    assert c.put(f"{ADM}/{draft.json()['id']}", json={**draft.json(), "status": "published"}).status_code == 403
    assert c.delete(f"{ADM}/{draft.json()['id']}").status_code == 403
    assert c.post("/api/admin/resource-unlocks/1/refund", json={"note": "thử quyền"}).status_code == 403
