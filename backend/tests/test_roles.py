"""Vai trò & phân quyền: quản trị viên tạo vai trò, tick từng quyền; máy chủ kiểm quyền trên mọi API quản trị."""

import pytest
from fastapi.testclient import TestClient

from app import permissions
from app.auth import require_admin
from tests.conftest import STAFF_PW, make_role, register

ROLES = "/api/admin/roles"
PW = "matkhau-vaitro-123"


def _routes(rs):
    for r in rs:
        if hasattr(r, "dependant"):
            yield r
        elif hasattr(r, "original_router"):
            yield from _routes(r.original_router.routes)
        elif hasattr(r, "routes"):
            yield from _routes(r.routes)


def _calls(dep):
    for d in dep.dependencies:
        yield d.call
        yield from _calls(d)


def _admin_routes():
    from app.main import app

    return [r for r in _routes(app.routes) if r.path.startswith("/api/admin")]


def test_moi_route_admin_deu_gan_quyen():
    """Thêm API quản trị mà quên gắn quyền → test này hỏng."""
    free = {"/api/admin/auth/login", "/api/admin/auth/logout", "/api/admin/auth/me", "/api/admin/auth/password", "/api/admin/meta"}
    admin_only = ("/api/admin/users", "/api/admin/roles", "/api/admin/mcp")
    routes = _admin_routes()
    assert len(routes) > 150
    used = set()
    for r in routes:
        calls = list(_calls(r.dependant))
        perms = {p for c in calls for p in getattr(c, "perms", ())}
        used |= perms
        if r.path in free:
            continue
        if r.path.startswith(admin_only):
            assert require_admin in calls, r.path
        elif r.path.startswith("/api/admin/enrich/"):
            assert any(getattr(c, "__module__", "") == "app.enrich.permissions" for c in calls), r.path
        else:
            assert perms and perms <= permissions.ALL, f"{r.methods} {r.path} chưa gắn quyền"
    checked_inside = {"submissions.redecide", "resources.publish"}  # kiểm trong hàm: đổi trạng thái đăng / gỡ khi lưu tài liệu
    missing = {p for p in permissions.ALL if not p.startswith("enrich.")} - used - checked_inside
    assert not missing, f"Quyền có trong danh mục nhưng không API nào dùng: {missing}"


def test_vai_tro_khong_quyen_bi_chan_moi_route(admin):
    rid = admin.post(ROLES, json={"name": "Trống", "permissions": []}).json()["id"]
    c = _new_staff(admin, rid, "trong@leadscan.vn")
    for r in _admin_routes():
        if "/auth/" in r.path or r.path == "/api/admin/meta":
            continue
        path = r.path
        for name in r.param_convertors if hasattr(r, "param_convertors") else ():
            path = path.replace("{%s}" % name, "1")
        for m in r.methods - {"HEAD"}:
            code = c.request(m, path, json={} if m != "GET" else None).status_code
            assert code == 403, f"{m} {path} → {code}"


def _new_staff(admin, role_id: int, email: str) -> TestClient:
    from app.main import app

    r = admin.post("/api/admin/users", json={"email": email, "full_name": "NV", "role_id": role_id, "password": PW})
    assert r.status_code == 201, r.text
    c = TestClient(app)
    assert c.post("/api/admin/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def test_tao_vai_tro_va_doi_quyen_co_hieu_luc_ngay(admin):
    cid = register(admin)
    r = admin.post(ROLES, json={"name": "Chăm sóc khách", "description": "CSKH", "permissions": ["companies.edit"]})
    assert r.status_code == 201
    role = r.json()
    assert role["permissions"] == ["companies.edit", "companies.view"]  # sửa thì phải xem được
    c = _new_staff(admin, role["id"], "cskh@leadscan.vn")
    me = c.get("/api/admin/auth/me").json()
    assert me["role_name"] == "Chăm sóc khách" and me["permissions"] == ["companies.edit", "companies.view"]
    assert c.patch(f"/api/admin/companies/{cid}", json={"status": "contacted"}).status_code == 200
    assert c.get("/api/admin/orders").status_code == 403

    body = {"name": "Chăm sóc khách", "permissions": ["companies.view", "payments.view"]}
    assert admin.put(f"{ROLES}/{role['id']}", json=body).json()["users"] == 1
    assert c.get("/api/admin/orders").status_code == 200
    assert c.patch(f"/api/admin/companies/{cid}", json={"status": "active"}).status_code == 403


def test_quyen_tung_bi_khoa_cung_cho_admin_gio_gan_duoc(admin):
    cid = register(admin)
    c = _new_staff(admin, make_role("Xoá khách", {"companies.view", "companies.delete"}), "xoa@leadscan.vn")
    assert c.delete(f"/api/admin/companies/{cid}").status_code == 204


def test_kiem_tra_du_lieu_vai_tro(admin):
    r = admin.post(ROLES, json={"name": "Kế toán", "permissions": ["invoices.edit"]})
    rid = r.json()["id"]
    assert admin.post(ROLES, json={"name": "KẾ TOÁN", "permissions": []}).status_code == 409
    assert admin.post(ROLES, json={"name": "X1", "permissions": ["khong.co"]}).status_code == 422
    assert admin.post(ROLES, json={"name": " ", "permissions": []}).status_code == 422
    assert admin.put(f"{ROLES}/9999", json={"name": "Không có", "permissions": []}).status_code == 404
    _new_staff(admin, rid, "kt@leadscan.vn")
    assert admin.delete(f"{ROLES}/{rid}").status_code == 409  # còn người giữ
    uid = next(u["id"] for u in admin.get("/api/admin/users").json() if u["email"] == "kt@leadscan.vn")
    assert admin.patch(f"/api/admin/users/{uid}", json={"role": "admin"}).json()["role_id"] is None
    assert admin.patch(f"/api/admin/users/{uid}", json={"role": "staff"}).status_code == 422  # phải chọn vai trò
    assert admin.delete(f"{ROLES}/{rid}").status_code == 204


def test_nhan_vien_bat_buoc_co_vai_tro(admin):
    base = {"email": "a@leadscan.vn", "full_name": "A", "password": PW}
    assert admin.post("/api/admin/users", json=base).status_code == 422
    assert admin.post("/api/admin/users", json={**base, "role_id": 999}).status_code == 422
    assert admin.post("/api/admin/users", json={**base, "role": "admin"}).status_code == 201


def test_vai_tro_du_quyen_van_khong_quan_ly_duoc_vai_tro_va_nhan_vien(admin):
    """Không tự nâng quyền: giữ mọi quyền trong danh mục vẫn không phải quản trị viên."""
    rid = make_role("Tất cả", permissions.ALL)
    c = _new_staff(admin, rid, "full@leadscan.vn")
    me = c.get("/api/admin/auth/me").json()
    assert c.get(ROLES).status_code == 403
    assert c.post(ROLES, json={"name": "Hack", "permissions": []}).status_code == 403
    assert c.put(f"{ROLES}/{rid}", json={"name": "Hack", "permissions": []}).status_code == 403
    assert c.delete(f"{ROLES}/{rid}").status_code == 403
    assert c.patch(f"/api/admin/users/{me['id']}", json={"role": "admin"}).status_code == 403


def test_quyen_lam_giau_theo_vai_tro(admin):
    c = _new_staff(admin, make_role("Xem kho A", {"enrich.a.read"}), "khoa@leadscan.vn")
    assert c.get("/api/admin/enrich/meta").json()["caps"] == ["a.read"]
    assert c.get("/api/admin/enrich/companies").status_code == 200
    assert c.get("/api/admin/enrich/persons").status_code == 403


def test_chi_check_in(admin):
    c = _new_staff(admin, make_role("Soát vé", {"event_regs.checkin"}), "ve@leadscan.vn")
    assert c.get("/api/admin/event-registrations/by-code/KHONGCO").status_code == 404
    assert c.get("/api/admin/event-registrations").status_code == 403


def test_ghi_chu_va_khoa_doi_tac_tach_quyen(admin):
    from app import db as dbmod
    from app.models import PartnerUser

    with dbmod.new_session() as db:
        cols = {c.name for c in PartnerUser.__table__.columns}
        vals = {"code": "DT-1", "email": "dt@x.vn", "phone": "0901234567", "phone_key": "0901234567", "full_name": "ĐT", "password_hash": "x", "kind": "individual", "province": "Hà Nội", "tax_code": ""}
        p = PartnerUser(**{k: v for k, v in vals.items() if k in cols})
        db.add(p)
        db.commit()
        pid = p.id
    only_note = _new_staff(admin, make_role("Ghi chú", {"partners.view", "partners.edit"}), "n1@leadscan.vn")
    only_lock = _new_staff(admin, make_role("Khoá", {"partners.view", "partners.manage"}), "n2@leadscan.vn")
    url = f"/api/admin/partners/{pid}"
    lock = {"status": "locked", "reason": "Vi phạm"}
    assert only_note.patch(url, json={"note": "gọi lại"}).status_code == 200
    assert only_note.patch(url, json=lock).status_code == 403
    assert only_lock.patch(url, json={"note": "khác"}).status_code == 403
    assert only_lock.patch(url, json=lock).status_code == 200


def test_tai_khoan_cong_chi_co_quyen_su_kien(admin):
    rid = make_role("Rộng", permissions.ALL)
    r = admin.post("/api/admin/users", json={"email": "c@c89.vn", "full_name": "C", "role_id": rid, "site": "c89", "password": PW})
    assert {p.split(".")[0] for p in r.json()["permissions"]} == {"events", "event_regs", "club_members"}


def test_expand_bac_cau():
    assert permissions.expand(["enrich.b.export"]) == {"enrich.b.export", "enrich.b.read", "enrich.a.export", "enrich.a.read"}
    assert permissions.expand(["event_regs.checkin"]) == {"event_regs.checkin"}
    for p in permissions.ALL:
        assert permissions.expand([p]) <= permissions.ALL
    for caps in permissions.ENRICH_ROLE_CAPS.values():
        assert {"enrich." + c for c in caps} <= permissions.ALL


def test_khong_co_quyen_mo_rong_khi_nang_cap(monkeypatch, tmp_path):
    """Migration: nhân viên cũ giữ nguyên quyền, không hơn không kém."""
    import os

    if os.environ.get("LEADSCAN_TEST_DATABASE_URL"):
        pytest.skip("chỉ kiểm trên SQLite tạm")
    import importlib.util
    from pathlib import Path

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    f = next(Path(__file__).parents[1].glob("migrations/versions/c4f8a2d6e1b9_*.py"))
    spec = importlib.util.spec_from_file_location("mig", f)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    engine = sa.create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE admin_users (id INTEGER PRIMARY KEY, role VARCHAR(16) NOT NULL, enrich_role VARCHAR(16), site VARCHAR(20))"))
        conn.execute(sa.text("INSERT INTO admin_users VALUES (1,'admin','phan_tich',NULL),(2,'staff',NULL,NULL),(3,'staff','kinh_doanh',NULL),(4,'staff','bien_tap','c89')"))
        with Operations.context(MigrationContext.configure(conn)):
            mig.upgrade()
            got = {u: (n, e) for u, n, e in conn.execute(sa.text("SELECT u.id, r.name, u.enrich_role FROM admin_users u LEFT JOIN admin_roles r ON r.id = u.role_id"))}
            assert got == {1: (None, "phan_tich"), 2: ("Nhân viên", None), 3: ("Nhân viên – Nhân viên kinh doanh", None), 4: ("Nhân viên", None)}
            mig.downgrade()
            back = dict(conn.execute(sa.text("SELECT id, enrich_role FROM admin_users")).all())
            assert back == {1: "phan_tich", 2: None, 3: "kinh_doanh", 4: None}
    assert set(mig.STAFF) == permissions.expand(mig.STAFF) <= permissions.ALL
    for key, caps in permissions.ENRICH_ROLE_CAPS.items():
        assert set(mig.ENRICH[key][1].split()) == caps


def test_tai_khoan_cu_chua_gan_vai_tro_khong_co_quyen(staff_id):
    from app import db as dbmod
    from app.main import app
    from app.models import AdminUser

    with dbmod.new_session() as db:
        db.get(AdminUser, staff_id).role_id = None
        db.commit()
    c = TestClient(app)
    assert c.post("/api/admin/auth/login", json={"email": "staff@leadscan.vn", "password": STAFF_PW}).status_code == 200
    assert c.get("/api/admin/auth/me").json()["role_name"] == "Chưa gán vai trò"
    assert c.get("/api/admin/companies").status_code == 403
