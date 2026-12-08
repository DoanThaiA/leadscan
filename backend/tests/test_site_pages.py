"""Trang nội dung sửa trên quản trị: trang Mô hình (/gioi-thieu/mo-hinh)."""

import copy

from tests.conftest import make_role

PUB = "/api/pages/mo-hinh"
ADM = "/api/admin/pages/mo-hinh"


def test_cong_khai_hien_noi_dung_mac_dinh(client):
    r = client.get(PUB)
    assert r.status_code == 200
    d = r.json()
    assert d["hero"]["title"].startswith("Mô hình phễu nội dung LeadScan.net")
    ids = [s["id"] for s in d["sections"]]
    assert ids[:4] == ["tom-tat", "hoc-tu-founderpath", "mo-hinh-moi", "kinh-te-diem"] and "lo-trinh" in ids
    assert client.get("/api/pages/khong-co").status_code == 404


def test_admin_sua_luu_lich_su_va_khoi_phuc(admin, client):
    d = admin.get(ADM).json()
    assert d["is_default"] is True and d["revisions"] == [] and d["path"] == "/gioi-thieu/mo-hinh"
    c = copy.deepcopy(d["content"])
    c["hero"]["title"] = "Tiêu đề mới"
    c["sections"][0]["blocks"].append({"type": "callout", "tone": "gold", "title": "Ghi chú", "text": "**Đậm** thử"})
    r = admin.put(ADM, json={"content": c, "note": "đổi tiêu đề"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["is_default"] is False and out["updated_by"] == "Quản Trị"
    assert [x["note"] for x in out["revisions"]] == ["đổi tiêu đề"]
    assert client.get(PUB).json()["hero"]["title"] == "Tiêu đề mới"

    # Lưu lại y nguyên → không sinh thêm bản lịch sử
    assert len(admin.put(ADM, json={"content": c}).json()["revisions"]) == 1

    # Bản cũ (trước lần lưu) = nội dung mặc định
    rev = admin.get(f"{ADM}/revisions/{out['revisions'][0]['id']}").json()
    assert rev == admin.get(f"{ADM}/default").json()
    assert rev["hero"]["title"] != "Tiêu đề mới"


def test_kiem_tra_cau_truc(admin):
    c = admin.get(ADM).json()["content"]
    bad = copy.deepcopy(c)
    bad["sections"][1]["id"] = bad["sections"][0]["id"]
    assert admin.put(ADM, json={"content": bad}).status_code == 422
    bad = copy.deepcopy(c)
    bad["sections"][0]["blocks"].append({"type": "table", "columns": ["A", "B"], "rows": [["1", "2", "3"]]})
    assert admin.put(ADM, json={"content": bad}).status_code == 422
    bad = copy.deepcopy(c)
    bad["sections"][0]["blocks"].append({"type": "script", "text": "x"})
    assert admin.put(ADM, json={"content": bad}).status_code == 422


def test_quyen(client, admin_id, staff):
    from app.main import app
    from fastapi.testclient import TestClient

    assert staff.get(ADM).status_code == 403  # vai trò "Nhân viên" mặc định chưa có quyền trang
    rid = make_role("Biên tập trang", ["pages.view"])
    from app import db as dbmod
    from app.models import AdminUser
    from sqlalchemy import select

    with dbmod.new_session() as db:
        u = db.scalar(select(AdminUser).where(AdminUser.email == "staff@leadscan.vn"))
        u.role_id = rid
        db.commit()
    assert staff.get(ADM).status_code == 200
    c = staff.get(ADM).json()["content"]
    assert staff.put(ADM, json={"content": c}).status_code == 403
    assert TestClient(app).get(ADM).status_code == 401
