"""Cùng sự kiện đăng ở leadscan / c89 / epc (cùng tên + cùng ngày) dùng chung 1 bộ ảnh, 1 thư mục trên R2."""

from sqlalchemy import select
from test_event_photos import EVENTS, EPC, _enable, _faces, _photo, _search, _upload, face  # noqa: F401 (face: fixture)
from test_events import make_event, r2  # noqa: F401 (r2: fixture)

from app import db as dbmod
from app.models_events import Event
from app.models_photos import EventPhoto
from app.services import event_photo_groups as grp

C89 = {"X-LeadScan-Site": "c89"}


def _ev(eid: int) -> Event:
    with dbmod.new_session() as db:
        e = db.get(Event, eid)
        db.expunge(e)
        return e


def _keys(r2) -> set[str]:
    return {k.split("/")[2] for k in r2.objects if k.startswith("SUKIEN/anh/")}


def test_cung_ten_cung_ngay_o_3_trang_dung_chung_anh(admin, client, r2, face):
    a = make_event(admin)
    _enable(admin, a["id"])
    ids = _upload(admin, r2, a["id"], [(200, 30, 30), (30, 30, 200)])
    # đăng lại ở c89 và epc: tên khác hoa thường / khoảng trắng vẫn tính là cùng sự kiện
    b = make_event(admin, site="c89", title="  business matching CLB CEO1989  ×  Coolmate ")
    c = make_event(admin, site="epc")
    assert _ev(b["id"]).photo_owner_id == a["id"] and _ev(c["id"]).photo_owner_id == a["id"]
    # cài đặt thư viện chép sang cả nhóm → 3 trang đều mở thư viện, cùng ảnh
    for slug, h in ((a["slug"], None), (b["slug"], C89), (c["slug"], EPC)):
        g = client.get(f"/api/events/{slug}/photos", headers=h)
        assert g.status_code == 200 and g.json()["total"] == 2, (slug, g.text)
    r = _search(client, c["slug"], (30, 30, 200), EPC)
    assert r.status_code == 200 and r.json()["sure"] == 1
    assert client.post(f"/api/events/{b['slug']}/photos/{ids[0]}/download", headers=C89).status_code == 200

    # tải ảnh lên ở trang epc → vào bộ ảnh chung, cùng thư mục R2
    more = _upload(admin, r2, c["id"], [(30, 200, 30)])
    assert _photo(more[0]).event_id == a["id"]
    assert _keys(r2) == {str(a["id"])}
    # trang quản trị ảnh của c89 thấy cả nhóm
    d = admin.get(f"{EVENTS}/{b['id']}/photos").json()
    assert d["total"] == 3 and d["event"]["id"] == b["id"]
    assert [(m["site"], m["owner"], m["current"]) for m in d["group"]] == [("leadscan", True, False), ("c89", False, True), ("epc", False, False)]
    # đổi cài đặt ở 1 trang → cả nhóm đổi
    _enable(admin, b["id"], photo_categories=["Gala"])
    assert _ev(a["id"]).photo_categories == ["Gala"] and _ev(c["id"]).photo_categories == ["Gala"]


def test_khac_ngay_hoac_cung_trang_thi_khong_gop(admin, r2):
    a = make_event(admin)
    b = make_event(admin, site="c89", starts_at="2026-12-03T14:00:00", ends_at="2026-12-03T20:00:00")
    c = make_event(admin)  # cùng trang leadscan: 2 sự kiện riêng
    assert _ev(b["id"]).photo_owner_id is None and _ev(c["id"]).photo_owner_id is None
    assert _ev(a["id"]).photo_owner_id is None
    # sửa ngày cho khớp → gộp
    r = admin.put(f"{EVENTS}/{b['id']}", json={**admin.get(f"{EVENTS}/{b['id']}").json(), "starts_at": "2026-12-02T09:00:00", "ends_at": "2026-12-02T20:00:00"})
    assert r.status_code == 200, r.text
    assert _ev(b["id"]).photo_owner_id == a["id"]  # chưa có ảnh: sự kiện leadscan tạo trước giữ ảnh


def test_hai_trang_da_co_anh_thi_gop_bo_trung_va_chuyen_ve_1_thu_muc(admin, client, r2, face):
    a = make_event(admin)
    _enable(admin, a["id"], photo_categories=["Phiên sáng"])
    _upload(admin, r2, a["id"], [(200, 30, 30), (30, 30, 200), (30, 200, 30)])
    # epc tạo khác ngày → riêng, tải ảnh (1 ảnh trùng)
    b = make_event(admin, site="epc", starts_at="2026-12-09T14:00:00", ends_at="2026-12-09T20:00:00")
    _enable(admin, b["id"], photo_categories=["Gala"])
    _upload(admin, r2, b["id"], [(200, 30, 30), (200, 200, 30)], headers=None)
    assert _keys(r2) == {str(a["id"]), str(b["id"])}
    # sửa ngày → gộp: nhóm nhiều ảnh hơn (a) giữ ảnh, ảnh trùng bỏ, mục ảnh gộp
    body = admin.get(f"{EVENTS}/{b['id']}").json()
    admin.put(f"{EVENTS}/{b['id']}", json={**body, "starts_at": "2026-12-02T14:00:00", "ends_at": "2026-12-02T20:30:00"})
    assert _ev(b["id"]).photo_owner_id == a["id"]
    with dbmod.new_session() as db:
        photos = db.scalars(select(EventPhoto).where(EventPhoto.event_id == a["id"])).all()
        assert len(photos) == 4
    assert _ev(a["id"]).photo_categories == ["Phiên sáng", "Gala"] == _ev(b["id"]).photo_categories
    assert _faces(a["id"]) >= 4 and _faces(b["id"]) == 0
    # worker (eager) đã chuyển tệp về thư mục của a, xoá bản cũ
    assert _keys(r2) == {str(a["id"])}
    assert all(p.original_key.startswith(f"SUKIEN/anh/{a['id']}/") for p in photos)
    g = client.get(f"/api/events/{b['slug']}/photos", headers=EPC).json()
    assert g["total"] == 4
    assert all(f"SUKIEN/anh/{a['id']}/" in it["thumb"] for it in g["items"])


def test_tach_rieng_va_dung_chung_lai(admin, client, r2, face):
    a = make_event(admin)
    _enable(admin, a["id"])
    _upload(admin, r2, a["id"], [(200, 30, 30)])
    b = make_event(admin, site="c89")
    assert admin.post(f"{EVENTS}/{b['id']}/photos/unlink", headers=C89).status_code == 200
    e = _ev(b["id"])
    assert e.photo_owner_id is None and e.photo_shared is False
    assert admin.get(f"{EVENTS}/{b['id']}/photos").json()["total"] == 0  # thư viện riêng, rỗng
    assert admin.get(f"{EVENTS}/{a['id']}/photos").json()["total"] == 1  # ảnh ở lại
    # sửa sự kiện / lượt dọn không tự gộp lại
    assert grp.link_all() == 0 and _ev(b["id"]).photo_owner_id is None
    r = admin.post(f"{EVENTS}/{b['id']}/photos/share")
    assert r.status_code == 200 and len(r.json()["group"]) == 2
    assert _ev(b["id"]).photo_owner_id == a["id"]


def test_tach_rieng_su_kien_giu_anh_thi_anh_o_lai_voi_trang_con_lai(admin, r2, face):
    a = make_event(admin)
    _enable(admin, a["id"])
    ids = _upload(admin, r2, a["id"], [(200, 30, 30)])
    b = make_event(admin, site="c89")
    admin.post(f"{EVENTS}/{a['id']}/photos/unlink")
    assert _photo(ids[0]).event_id == b["id"]
    assert _ev(a["id"]).photo_shared is False and _ev(b["id"]).photo_owner_id is None
    assert _keys(r2) == {str(b["id"])}


def test_xoa_su_kien_giu_anh_thi_chuyen_anh_cho_trang_con_lai(admin, client, r2, face):
    a = make_event(admin)
    _enable(admin, a["id"])
    ids = _upload(admin, r2, a["id"], [(200, 30, 30), (30, 30, 200)])
    b = make_event(admin, site="epc")
    c = make_event(admin, site="c89")
    assert admin.delete(f"{EVENTS}/{a['id']}").status_code == 204
    # leadscan không còn → epc (tạo trước) giữ ảnh, c89 trỏ về epc
    assert _photo(ids[0]).event_id == b["id"]
    assert _ev(c["id"]).photo_owner_id == b["id"] and _ev(b["id"]).photo_owner_id is None
    assert _faces(b["id"]) >= 2
    assert client.get(f"/api/events/{c['slug']}/photos", headers=C89).json()["total"] == 2
    assert _keys(r2) == {str(b["id"])}
    # xoá sự kiện dùng chung (không giữ ảnh) → ảnh còn nguyên
    assert admin.delete(f"{EVENTS}/{c['id']}").status_code == 204
    assert _photo(ids[0]).event_id == b["id"]
    # xoá sự kiện cuối cùng → xoá ảnh
    assert admin.delete(f"{EVENTS}/{b['id']}").status_code == 204
    assert not r2.objects


def test_lan_don_gop_su_kien_tao_truoc_khi_co_tinh_nang(admin, client, r2, face):
    a = make_event(admin)
    _enable(admin, a["id"])
    _upload(admin, r2, a["id"], [(200, 30, 30)])
    b = make_event(admin, site="c89")
    # giả lập dữ liệu cũ: 2 sự kiện chưa gộp
    with dbmod.new_session() as db:
        db.get(Event, b["id"]).photo_owner_id = None
        db.commit()
    assert grp.link_all() == 1
    assert _ev(b["id"]).photo_owner_id == a["id"]
    assert client.get(f"/api/events/{b['slug']}/photos", headers=C89).json()["total"] == 1


def test_cong_c89_khong_mo_duoc_trang_anh_su_kien_cua_trang_khac(admin, r2):
    a = make_event(admin)
    r = admin.get(f"{EVENTS}/{a['id']}/photos", headers=C89)
    assert r.status_code == 404
