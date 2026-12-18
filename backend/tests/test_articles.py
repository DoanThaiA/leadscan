"""Cẩm nang (blog SEO): admin soạn / đăng / hẹn giờ, trang công khai chỉ thấy bài đã đăng, lệnh import-articles."""

import json
from datetime import timedelta

import pytest

from app.cli import main as cli
from app.db import utcnow
from app.services import storage
from tests.test_partner import new_client


def body(**over) -> dict:
    b = {
        "title": "Cách tìm khách hàng B2B cho nhà máy bao bì",
        "excerpt": "5 nguồn khách hàng doanh nghiệp đang cần mua bao bì.",
        "category": "Tìm khách hàng B2B",
        "body": "## Vì sao khó\nNội dung **đậm** và [cơ hội bao bì](/co-hoi/nganh/bao-bi-in-an).\n\n- Ý 1\n- Ý 2",
        "status": "published",
    }
    b.update(over)
    return b


def test_admin_create_publish_and_public(admin):
    r = admin.post("/api/admin/articles", json=body())
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["slug"] == "cach-tim-khach-hang-b2b-cho-nha-may-bao-bi" and a["is_live"] and a["published_at"] and a["author_name"] == ""
    # trùng tiêu đề → slug tự thêm số
    assert admin.post("/api/admin/articles", json=body(status="draft")).json()["slug"].endswith("-2")

    anon = new_client()
    lst = anon.get("/api/articles").json()
    assert lst["total"] == 1 and lst["items"][0]["slug"] == a["slug"] and "body" not in lst["items"][0]
    assert ["Tìm khách hàng B2B", 1] in lst["categories"]
    d = anon.get(f"/api/articles/{a['slug']}").json()
    assert d["body"].startswith("## Vì sao") and d["author_name"] == "LeadScan" and d["reading_minutes"] >= 1 and d["related"] == []
    assert anon.get(f"/api/articles/{a['slug']}-2").status_code == 404  # bản nháp không công khai


def test_schedule_and_update_keeps_date(admin):
    future = (utcnow() + timedelta(days=2)).isoformat() + "Z"
    a = admin.post("/api/admin/articles", json=body(published_at=future)).json()
    assert a["is_live"] is False
    anon = new_client()
    assert anon.get("/api/articles").json()["total"] == 0 and anon.get(f"/api/articles/{a['slug']}").status_code == 404
    # sửa bài, để trống ngày đăng → giữ ngày hẹn cũ
    b = admin.put(f"/api/admin/articles/{a['id']}", json=body(title="Tiêu đề mới cho bài hẹn giờ", slug=a["slug"])).json()
    assert b["published_at"] == a["published_at"] and b["slug"] == a["slug"]
    past = (utcnow() - timedelta(hours=1)).isoformat() + "Z"
    admin.put(f"/api/admin/articles/{a['id']}", json=body(published_at=past, slug=a["slug"]))
    assert anon.get("/api/articles").json()["total"] == 1


def test_related_and_category_filter(admin):
    for i, cat in enumerate(["Tìm khách hàng B2B", "Tìm khách hàng B2B", "Đối tác & hoa hồng"]):
        admin.post("/api/admin/articles", json=body(title=f"Bài số {i} về khách hàng B2B", category=cat))
    anon = new_client()
    assert anon.get("/api/articles?category=%C4%90%E1%BB%91i%20t%C3%A1c%20%26%20hoa%20h%E1%BB%93ng").json()["total"] == 1
    d = anon.get("/api/articles/bai-so-0-ve-khach-hang-b2b").json()
    assert [r["slug"] for r in d["related"]][0] == "bai-so-1-ve-khach-hang-b2b" and len(d["related"]) == 2


def test_validation_and_permissions(admin, staff):
    bad = admin.post("/api/admin/articles", json=body(title="abc", status="x", cover_image="java script:x"))
    assert bad.status_code == 422 and {"title", "status", "cover_image"} <= set(bad.json()["fields"])
    a = staff.post("/api/admin/articles", json=body()).json()  # nhân viên được soạn
    assert staff.delete(f"/api/admin/articles/{a['id']}").status_code == 403  # chỉ quản trị viên được xoá
    assert admin.delete(f"/api/admin/articles/{a['id']}").status_code == 204
    assert new_client().get("/api/admin/articles").status_code == 401


def test_import_articles_cli(tmp_path, admin):
    (tmp_path / "a.json").write_text(json.dumps([
        {"_note": "bỏ qua", "title": "Hoa hồng giới thiệu khách hàng B2B tính thế nào", "body": ["## Mở đầu", "Nội dung"], "category": "Đối tác & hoa hồng"},
    ], ensure_ascii=False), encoding="utf-8")
    assert cli(["import-articles", str(tmp_path)]) == 0
    lst = admin.get("/api/admin/articles").json()
    assert lst["counts"] == {"draft": 1} and lst["items"][0]["slug"] == "hoa-hong-gioi-thieu-khach-hang-b2b-tinh-the-nao"
    assert cli(["import-articles", str(tmp_path), "--status", "published"]) == 0  # chạy lại = cập nhật, không nhân bản
    assert new_client().get("/api/articles").json()["total"] == 1
    assert admin.get(f"/api/admin/articles/{lst['items'][0]['id']}").json()["body"] == "## Mở đầu\nNội dung"


def test_area_filter_counts_and_related(admin):
    admin.post("/api/admin/articles", json=body(title="Tìm khách hàng B2B tại Bắc Ninh", area="bac-ninh"))
    admin.post("/api/admin/articles", json=body(title="Tìm khách hàng B2B miền Bắc nói chung", area="mien-bac", category="Kiến thức ngành"))
    admin.post("/api/admin/articles", json=body(title="Bài chung không gắn khu vực nào", category="Kiến thức ngành"))
    anon = new_client()
    lst = anon.get("/api/articles?areas=bac-ninh,mien-bac").json()
    assert lst["total"] == 2 and {i["area"] for i in lst["items"]} == {"bac-ninh", "mien-bac"}
    assert lst["area_counts"] == {"bac-ninh": 1, "mien-bac": 1}
    assert anon.get("/api/articles?areas=bac-ninh").json()["total"] == 1
    assert anon.get("/api/articles?areas=,,").json()["total"] == 3  # chỉ dấu phẩy = không lọc
    # liên quan: cùng khu vực trước, rồi cùng chủ đề (bài số 3), rồi còn lại
    d = anon.get("/api/articles/tim-khach-hang-b2b-tai-bac-ninh").json()
    assert d["area"] == "bac-ninh" and len(d["related"]) == 2 and len({r["slug"] for r in d["related"]}) == 2
    bad = admin.post("/api/admin/articles", json=body(title="Bài sai khu vực thử", area="Bắc Ninh!"))
    assert bad.status_code == 422 and "area" in bad.json()["fields"]



def test_sections_crud_and_public_scope(admin, staff):
    secs = admin.get("/api/admin/article-sections").json()["items"]
    cam = next(x for x in secs if x["slug"] == "cam-nang")
    assert cam["is_default"]
    r = admin.post("/api/admin/article-sections", json={"name": "Tuyển dụng", "description": "Câu chuyện đội ngũ"})
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["slug"] == "tuyen-dung" and job["total"] == 0
    assert admin.post("/api/admin/article-sections", json={"name": "Tuyển dụng"}).status_code == 409  # trùng đường dẫn

    a = admin.post("/api/admin/articles", json=body(title="Một ngày làm việc ở LeadScan", category="Văn hoá", section_id=job["id"])).json()
    assert a["section_id"] == job["id"] and a["section"] == "tuyen-dung"
    admin.post("/api/admin/articles", json=body())  # không chọn danh mục → Cẩm nang
    assert admin.post("/api/admin/articles", json=body(title="Bài vào danh mục không tồn tại", section_id=9999)).status_code == 422

    anon = new_client()
    assert anon.get("/api/articles").json()["total"] == 2
    t = anon.get("/api/articles?section=tuyen-dung").json()
    assert t["total"] == 1 and t["categories"] == [["Văn hoá", 1]]
    assert anon.get("/api/articles?section=cam-nang").json()["total"] == 1
    assert {x["slug"]: x["count"] for x in anon.get("/api/articles/sections").json()["items"]} == {"cam-nang": 1, "tuyen-dung": 1}
    assert anon.get(f"/api/articles/{a['slug']}").json()["related"] == []  # liên quan chỉ trong cùng danh mục
    assert admin.get(f"/api/admin/articles?section_id={job['id']}").json()["counts"] == {"published": 1}
    meta = admin.get("/api/admin/articles/meta").json()
    assert meta["topics"][str(job["id"])] == ["Văn hoá"] and "Tìm khách hàng B2B" in meta["topics"][str(cam["id"])]

    # ẩn danh mục → bài trong đó không còn công khai; slug không đổi khi sửa
    upd = admin.put(f"/api/admin/article-sections/{job['id']}", json={"name": "Tuyển dụng LeadScan", "slug": "khac", "is_active": False}).json()
    assert upd["slug"] == "tuyen-dung" and upd["name"] == "Tuyển dụng LeadScan" and upd["live"] == 0
    assert anon.get(f"/api/articles/{a['slug']}").status_code == 404 and anon.get("/api/articles").json()["total"] == 1
    assert admin.put(f"/api/admin/article-sections/{cam['id']}", json={"name": "Cẩm nang", "is_active": False}).status_code == 409

    # xoá: chỉ quản trị viên, chỉ khi trống, không xoá Cẩm nang
    assert staff.delete(f"/api/admin/article-sections/{job['id']}").status_code == 403
    assert admin.delete(f"/api/admin/article-sections/{job['id']}").status_code == 409
    admin.delete(f"/api/admin/articles/{a['id']}")
    assert admin.delete(f"/api/admin/article-sections/{job['id']}").status_code == 204
    assert admin.delete(f"/api/admin/article-sections/{cam['id']}").status_code == 409


# ------------------------------------------------------------------ video MP4 trong thân bài


@pytest.fixture
def r2():
    st = storage.MemoryStorage()
    storage.set_backend(st)
    yield st
    storage.set_backend(None)


MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


def test_tai_video_mp4_len_r2_chen_vao_bai_va_xem_cong_khai(admin, r2):
    init = admin.post("/api/admin/articles/videos/init", json={"filename": "Gioi thieu.MP4", "size": len(MP4)})
    assert init.status_code == 201, init.text
    init = init.json()
    assert init["content_type"] == "video/mp4" and init["upload_url"].startswith("memory://put/article-videos/upload/")
    r2.put_bytes(f"article-videos/upload/{init['upload_id']}", MP4, "video/mp4")  # thay cho trình duyệt PUT lên R2
    url = admin.post(f"/api/admin/articles/videos/{init['upload_id']}/complete").json()["url"]
    assert url == f"/api/articles/videos/{init['upload_id']}"
    assert f"article-videos/upload/{init['upload_id']}" not in r2.objects

    html = f'<p>Xem video:</p><figure><video src="{url}" controls autoplay onplay="x"></video><figcaption>Giới thiệu</figcaption></figure>'
    a = admin.post("/api/admin/articles", json=body(body=html)).json()
    assert f'<video src="{url}" controls preload="metadata" playsinline></video>' in a["body"] and "onplay" not in a["body"]

    anon = new_client()
    r = anon.get(url, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith(f"memory://get/article-videos/{init['upload_id']}")
    assert anon.get("/api/articles/videos/khong-co.mp4", follow_redirects=False).status_code == 404


def test_video_sai_loai_hoac_qua_lon_bi_tu_choi(admin, r2):
    assert admin.post("/api/admin/articles/videos/init", json={"filename": "clip.mov", "size": 100}).status_code == 400
    r = admin.post("/api/admin/articles/videos/init", json={"filename": "clip.mp4", "size": 10**10})
    assert r.status_code == 400 and "MB" in r.json()["detail"]
    init = admin.post("/api/admin/articles/videos/init", json={"filename": "clip.mp4", "size": 100}).json()
    r2.put_bytes(f"article-videos/upload/{init['upload_id']}", b"<html>khong phai video</html>", "video/mp4")
    r = admin.post(f"/api/admin/articles/videos/{init['upload_id']}/complete")
    assert r.status_code == 400 and r2.objects == {}


def test_tai_video_khi_chua_cau_hinh_r2_bao_loi_ro_rang(admin):
    r = admin.post("/api/admin/articles/videos/init", json={"filename": "clip.mp4", "size": 100})
    assert r.status_code == 503 and "R2" in r.json()["detail"]
