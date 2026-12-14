"""Lớp AI cho Tập đoàn TLC (tlc.leadscan.net): trang ghi danh + quản trị lớp / ghi danh."""

ADM = "/api/admin/tlc"


def enroll(client, slug="van-hanh", **over):
    d = {"full_name": "Nguyễn Văn A", "department": "Kế hoạch sản xuất", "website_url": "", "elapsed_ms": 5000}
    d.update(over)
    return client.post(f"/api/tlc/classes/{slug}/enroll", json=d)


def test_lop_mac_dinh_va_ghi_danh(client):
    items = client.get("/api/tlc/classes").json()["items"]
    assert [i["slug"] for i in items] == ["van-hanh", "kinh-doanh"]
    d = client.get("/api/tlc/classes/van-hanh").json()
    assert d["content"]["title"] == "AI cho vận hành" and d["capacity"] == 30 and d["left"] == 30
    assert d["others"] == [{"slug": "kinh-doanh", "title": "AI cho kinh doanh"}]
    assert [x["slug"] for x in d["classes"]] == ["van-hanh", "kinh-doanh"]
    assert len(d["content"]["agenda"]["items"]) == 8
    assert client.get("/api/tlc/classes/khong-co").status_code == 404

    r = enroll(client)
    assert r.status_code == 200 and r.json() == {"ok": True, "taken": 1, "left": 29}
    # trùng họ tên (không phân biệt hoa thường) + phòng ban → chặn
    r = enroll(client, full_name="  nguyễn   văn a ")
    assert r.status_code == 409
    # phòng ban phải nằm trong danh sách của lớp
    r = enroll(client, full_name="Trần B", department="Marketing")
    assert r.status_code == 422 and "department" in r.json()["fields"]
    assert enroll(client, full_name="", department="").json()["fields"].keys() == {"full_name", "department"}
    # gửi quá nhanh / honeypot
    assert enroll(client, full_name="Bot", elapsed_ms=100).status_code == 429
    assert enroll(client, full_name="Bot", website_url="x").json() == {"ok": True}
    assert client.get("/api/tlc/classes/van-hanh").json()["taken"] == 1


def test_het_ghe_dong_lop_va_quan_tri(admin, client):
    cls = admin.get(f"{ADM}/classes").json()["items"]
    vh = cls[0]
    body = {k: vh[k] for k in ("slug", "sort", "is_open", "content")} | {"capacity": 2}
    body["content"]["location"] = "Nhà máy TLC Hà Nội"
    r = admin.put(f"{ADM}/classes/{vh['id']}", json=body)
    assert r.status_code == 200 and r.json()["capacity"] == 2
    assert client.get("/api/tlc/classes/van-hanh").json()["content"]["location"] == "Nhà máy TLC Hà Nội"

    assert enroll(client, full_name="Người 1").status_code == 200
    assert enroll(client, full_name="Người 2").status_code == 200
    r = enroll(client, full_name="Người 3")
    assert r.status_code == 409 and "đủ 2 ghế" in r.json()["message"]

    lst = admin.get(f"{ADM}/enrollments", params={"class_id": vh["id"]}).json()
    assert lst["total"] == 2 and lst["items"][0]["class_title"] == "AI cho vận hành"
    eid = lst["items"][0]["id"]
    # huỷ → trả ghế; khôi phục khi đã đủ ghế → chặn
    assert admin.patch(f"{ADM}/enrollments/{eid}", json={"status": "cancelled", "note": "Bận"}).status_code == 200
    assert enroll(client, full_name="Người 3").status_code == 200
    assert admin.patch(f"{ADM}/enrollments/{eid}", json={"status": "registered"}).status_code == 409

    csv = admin.get(f"{ADM}/enrollments.csv", params={"class_id": vh["id"]})
    assert csv.status_code == 200 and "Người 3" in csv.text and "Đã huỷ" in csv.text

    # đóng ghi danh
    body["is_open"] = False
    admin.put(f"{ADM}/classes/{vh['id']}", json=body)
    assert enroll(client, full_name="Người 4").status_code == 409

    # đường dẫn trùng / dành riêng, xoá lớp còn ghi danh
    assert admin.put(f"{ADM}/classes/{vh['id']}", json=body | {"slug": "kinh-doanh"}).status_code == 409
    assert admin.put(f"{ADM}/classes/{vh['id']}", json=body | {"slug": "admin"}).status_code == 422
    assert admin.delete(f"{ADM}/classes/{vh['id']}").status_code == 409
    r = admin.post(f"{ADM}/classes", json=body | {"slug": "lop-3", "sort": 3})
    assert r.status_code == 201
    assert admin.delete(f"{ADM}/classes/{r.json()['id']}").status_code == 204


def test_can_dang_nhap(client):
    assert client.get(f"{ADM}/classes").status_code == 401
    assert client.get(f"{ADM}/enrollments.csv").status_code == 401


def test_nhan_sua_duoc(admin, client):
    d = client.get("/api/tlc/classes/van-hanh").json()
    assert d["content"]["labels"]["name"] == "Họ và tên"  # lớp tạo trước khi có nhãn vẫn nhận mặc định
    c = admin.get(f"{ADM}/classes").json()["items"][0]
    body = {k: c[k] for k in ("slug", "sort", "capacity", "is_open", "content")}
    body["content"]["labels"]["name"] = "Tên học viên"
    assert admin.put(f"{ADM}/classes/{c['id']}", json=body).status_code == 200
    assert client.get("/api/tlc/classes/van-hanh").json()["content"]["labels"]["name"] == "Tên học viên"
    assert client.get("/api/tlc/classes/van-hanh").json()["content"]["partner_logo"] == "/tlc/tlc-logo.png"
    body["content"]["partner_logo"] = "javascript:alert(1)"
    assert admin.put(f"{ADM}/classes/{c['id']}", json=body).status_code == 422
