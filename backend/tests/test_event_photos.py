"""Ảnh sự kiện: tải lên → đăng ảnh (ảnh nhỏ, watermark) → nhận diện khuôn mặt → thư viện công khai → tìm bằng selfie
→ tải ảnh gốc. Xem, tìm, tải đều không cần đăng nhập và miễn phí.

face-svc được giả lập: ảnh một màu, màu quyết định những ai có mặt trong ảnh (mỗi người 1 vector cố định).
"""

import base64
import hashlib
import io
import math
import random
from datetime import datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import func, select, update
from test_events import make_event, r2  # noqa: F401 (r2: fixture)

from app import db as dbmod
from app.db import utcnow
from app.models import WalletTransaction
from app.models_events import Event
from app.models_photos import EventPhoto, EventPhotoFace, FaceSearch
from app.services import event_photos, face_client

EVENTS = "/api/admin/events"
EPC = {"X-LeadScan-Site": "epc"}


def _vec(seed: int) -> list[float]:
    rnd = random.Random(seed)
    v = [rnd.gauss(0, 1) for _ in range(512)]
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def _near(v: list[float], seed: int, noise: float = 0.25) -> list[float]:
    """Cùng người, ảnh khác: vector gần (cosine ~0.97)."""
    rnd = random.Random(seed)
    w = [x + rnd.gauss(0, noise / math.sqrt(512)) for x in v]
    n = math.sqrt(sum(x * x for x in w))
    return [x / n for x in w]


PEOPLE = {"an": _vec(1), "binh": _vec(2), "chi": _vec(3)}
# màu ảnh → những người có mặt
SCENES = {(200, 30, 30): ["an", "binh"], (30, 200, 30): ["binh"], (30, 30, 200): ["chi"], (200, 200, 30): ["an"], (120, 120, 120): []}


def _color_of(data: bytes) -> tuple[int, int, int]:
    px = Image.open(io.BytesIO(data)).convert("RGB").getpixel((5, 5))
    return min(SCENES, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, px)))


def fake_face(data: bytes, mode: str) -> dict:
    img = Image.open(io.BytesIO(data))
    w, h = img.size
    who = SCENES[_color_of(data)]
    faces = []
    for i, name in enumerate(who):
        side = w // 6
        faces.append({
            "bbox": [i * side * 2, 10, i * side * 2 + side, 10 + side], "score": 0.9, "blur": 120.0, "size": side,
            "embedding": _near(PEOPLE[name], hash((name, w, i, mode)) & 0xFFFF),
        })
    return {"width": w, "height": h, "faces": faces}


def boom(data, mode):
    raise face_client.FaceServiceError("face-svc chết")


@pytest.fixture
def face():
    face_client.set_fake(fake_face)
    yield
    face_client.set_fake(None)


def _jpeg(color, size=(1200, 800)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _enable(admin, eid: int, **over) -> dict:
    body = {"photos_enabled": True, "face_search_until": None, "photo_categories": ["Phiên sáng", "Gala"]}
    body.update(over)
    r = admin.put(f"{EVENTS}/{eid}/photos/settings", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _upload(admin, r2, eid: int, colors: list, category: str = "", headers: dict | None = None) -> list[int]:
    """Giả lập trình duyệt: init → PUT lên R2 (MemoryStorage) → complete. Trả id ảnh."""
    blobs = [_jpeg(c) for c in colors]
    files = [{"filename": f"IMG_{i}.jpg", "size": len(b), "sha256": hashlib.sha256(b).hexdigest()} for i, b in enumerate(blobs)]
    r = admin.post(f"{EVENTS}/{eid}/photos/init", json={"category": category, "files": files}, headers=headers)
    assert r.status_code == 200, r.text
    ids = []
    by_sha = {hashlib.sha256(b).hexdigest(): b for b in blobs}
    for f in r.json()["files"]:
        if f.get("duplicate"):
            continue
        assert f["upload_url"].startswith("memory://put/SUKIEN/anh/")
        key = f["upload_url"].split("memory://put/", 1)[1].split("?", 1)[0]
        r2.put_bytes(key, by_sha[f["sha256"]], "image/jpeg")
        ids.append(f["photo_id"])
    r = admin.post(f"{EVENTS}/{eid}/photos/complete", json={"ids": ids}, headers=headers)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["queued"]) == sorted(ids)
    return ids


def _selfie(color) -> str:
    return base64.b64encode(_jpeg(color, (800, 800))).decode()


def _search(client, slug: str, color, headers: dict | None = None):
    return client.post(f"/api/events/{slug}/photos/search", json={"image": _selfie(color)}, headers=headers)


def _photo(pid: int) -> EventPhoto:
    with dbmod.new_session() as db:
        p = db.get(EventPhoto, pid)
        db.expunge(p)
        return p


def _faces(event_id: int | None = None) -> int:
    with dbmod.new_session() as db:
        stmt = select(func.count()).select_from(EventPhotoFace)
        if event_id is not None:
            stmt = stmt.where(EventPhotoFace.event_id == event_id)
        return db.scalar(stmt)


# ------------------------------------------------------------------ admin: đăng ảnh + nhận diện


def test_tai_len_xu_ly_tao_anh_nho_watermark_va_luu_khuon_mat(admin, r2, face):
    e = make_event(admin)
    s = _enable(admin, e["id"])
    assert s["photo_categories"] == ["Phiên sáng", "Gala"] and "photo_price" not in s
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30), (120, 120, 120)], "Gala")

    with dbmod.new_session() as db:
        photos = {p.id: p for p in db.scalars(select(EventPhoto))}
        assert {(p.status, p.face_status) for p in photos.values()} == {("done", "done")}
        assert [photos[i].face_count for i in ids] == [2, 1, 0]
        p = photos[ids[0]]
        assert (p.width, p.height, p.category) == (1200, 800, "Gala")
        assert p.thumb_key.endswith(".webp") and "/thumb/" in p.thumb_key and "/preview/" in p.preview_key
        thumb = Image.open(io.BytesIO(r2.get_bytes(p.thumb_key)))
        assert max(thumb.size) == 480
        # bản xem trước có watermark → khác màu nền trơn ở vài điểm
        prev = Image.open(io.BytesIO(r2.get_bytes(p.preview_key))).convert("RGB")
        assert len(prev.getcolors(maxcolors=100000) or []) > 10
        faces = db.scalars(select(EventPhotoFace).where(EventPhotoFace.photo_id == p.id)).all()
        assert len(faces) == 2 and all(0 <= v <= 1 for f in faces for v in f.bbox)

    out = admin.get(f"{EVENTS}/{e['id']}/photos").json()
    assert out["stats"]["by_status"] == {"done": 3} and out["stats"]["faces"] == 3
    assert out["stats"]["by_face"] == {"done": 3} and out["stats"]["face_off"] == ""
    assert out["items"][0]["face_status"] == "done" and out["face_statuses"]["failed"] == "Lỗi nhận diện"


def test_anh_trung_bo_qua_va_mo_sai_muc_bi_tu_choi(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])
    b = _jpeg((200, 30, 30))
    files = [{"filename": "lai.jpg", "size": len(b), "sha256": hashlib.sha256(b).hexdigest()}]
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "", "files": files})
    assert r.json()["files"][0]["duplicate"] is True
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "Không có", "files": files})
    assert r.status_code == 400
    bad = [{"filename": "a.gif", "size": 10, "sha256": "0" * 64}]
    assert "error" in admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "", "files": bad}).json()["files"][0]


def test_sha256_khai_bao_sai_thi_khong_dang(admin, client, r2, face):
    # trình duyệt khai báo mã băm của ảnh khác (cùng kích thước) → tệp thật không khớp → không đăng, không chống trùng sai
    e = make_event(admin)
    _enable(admin, e["id"])
    real, fake = _jpeg((200, 30, 30)), _jpeg((30, 200, 30))
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "", "files": [
        {"filename": "x.jpg", "size": len(real), "sha256": hashlib.sha256(fake).hexdigest()}]})
    f = r.json()["files"][0]
    r2.put_bytes(f["upload_url"].split("memory://put/", 1)[1].split("?", 1)[0], real, "image/jpeg")
    assert admin.post(f"{EVENTS}/{e['id']}/photos/complete", json={"ids": [f["photo_id"]]}).json()["queued"] == [f["photo_id"]]
    p = _photo(f["photo_id"])
    assert p.status == "failed" and "SHA-256" in p.error and not p.preview_key
    assert client.get(f"/api/events/{e['slug']}/photos").json()["total"] == 0
    assert _faces() == 0


def test_chua_put_len_r2_thi_complete_bao_thieu(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    b = _jpeg((30, 30, 200))
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "", "files": [{"filename": "x.jpg", "size": len(b), "sha256": hashlib.sha256(b).hexdigest()}]})
    pid = r.json()["files"][0]["photo_id"]
    out = admin.post(f"{EVENTS}/{e['id']}/photos/complete", json={"ids": [pid]}).json()
    assert out == {"queued": [], "missing": [pid]}


def test_chua_bat_face_svc_van_len_thu_vien_va_nhan_dien_lai_sau(admin, client, r2):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
    p = _photo(ids[0])
    assert p.status == "done" and p.face_status == "off" and p.face_count == 0 and "Chưa bật nhận diện" in p.face_error
    g = client.get(f"/api/events/{e['slug']}/photos").json()
    assert g["total"] == 1 and g["search_block"] == "Tính năng tìm ảnh bằng khuôn mặt chưa bật."

    face_client.set_fake(fake_face)
    try:
        assert admin.post(f"{EVENTS}/{e['id']}/photos/reindex", json={"ids": ids}).json()["queued"] == 1
        p = _photo(ids[0])
        assert (p.status, p.face_status, p.face_count) == ("done", "done", 2)
    finally:
        face_client.set_fake(None)


def test_face_svc_loi_anh_van_len_thu_vien_chi_bao_loi_nhan_dien(admin, client, r2):
    # review: lỗi nhận diện không được gỡ ảnh khỏi thư viện — đăng ảnh và nhận diện tách riêng
    face_client.set_fake(boom)
    try:
        e = make_event(admin)
        _enable(admin, e["id"])
        ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
        p = _photo(ids[0])
        assert p.status == "done" and p.preview_key and p.thumb_key
        assert p.face_status == "failed" and "face-svc chết" in p.face_error
        assert client.get(f"/api/events/{e['slug']}/photos").json()["total"] == 1  # khách vẫn thấy ảnh
        out = admin.get(f"{EVENTS}/{e['id']}/photos?status=face_failed").json()
        assert out["total"] == 1 and out["stats"]["by_face"] == {"failed": 1}
    finally:
        face_client.set_fake(None)

    face_client.set_fake(fake_face)  # face-svc chạy lại → "Xử lý lại ảnh lỗi"
    try:
        assert admin.post(f"{EVENTS}/{e['id']}/photos/reindex", json={"ids": [], "failed_only": True}).json()["queued"] == 1
        p = _photo(ids[0])
        assert (p.status, p.face_status, p.face_count, p.face_error) == ("done", "done", 2, "")
    finally:
        face_client.set_fake(None)


def test_xoa_anh_xoa_ca_tep_tren_r2(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
    assert any(k.startswith("SUKIEN/anh/") for k in r2.objects)
    assert admin.post(f"{EVENTS}/{e['id']}/photos/delete", json={"ids": ids}).json() == {"deleted": 1}
    assert not any(k.startswith("SUKIEN/anh/") for k in r2.objects)
    assert _faces() == 0


# ------------------------------------------------------------------ vector khuôn mặt: chỉ khi thư viện mở, luôn có hạn


def test_thu_vien_tat_thi_khong_tao_vector_bat_lai_moi_nhan_dien(admin, client, r2, face):
    e = make_event(admin)  # chưa bật thư viện
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (200, 200, 30)])
    assert {(_photo(i).status, _photo(i).face_status) for i in ids} == {("done", "off")}
    assert _faces() == 0 and "đang tắt" in _photo(ids[0]).face_error

    assert _enable(admin, e["id"])["queued"] == 2  # mở thư viện → nhận diện ngay
    assert _faces(e["id"]) == 3 and _photo(ids[0]).face_status == "done"
    assert _search(client, e["slug"], (200, 200, 30)).json()["sure"] == 2

    _enable(admin, e["id"], photos_enabled=False)  # tắt → xoá vector ngay, ảnh giữ nguyên
    assert _faces() == 0
    p = _photo(ids[0])
    assert (p.status, p.face_status, p.face_count) == ("done", "off", 0)


def test_de_trong_han_tim_thi_han_la_ngay_ket_thuc_cong_30_ngay(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])
    with dbmod.new_session() as db:
        ev = db.get(Event, e["id"])
        ev.starts_at, ev.ends_at = datetime(2020, 1, 1, 9), datetime(2020, 1, 2, 17)
        db.commit()
        assert event_photos.face_until(ev).isoformat() == "2020-02-01"
    assert _search(client, e["slug"], (200, 200, 30)).status_code == 403  # quá hạn → không tìm
    # quá hạn + 7 ngày → cleanup xoá vector dù hạn để trống (trước đây bị bỏ qua, giữ vô thời hạn)
    out = event_photos.cleanup()
    assert out["event_faces"] == 2 and _faces() == 0
    p = _photo(db_first_photo_id(e["id"]))
    assert p.status == "done" and p.face_status == "off" and "Hết hạn" in p.face_error


def db_first_photo_id(event_id: int) -> int:
    with dbmod.new_session() as db:
        return db.scalar(select(EventPhoto.id).where(EventPhoto.event_id == event_id))


def test_cleanup_xoa_vector_cua_thu_vien_da_tat_va_vector_selfie_cu(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])
    with dbmod.new_session() as db:
        db.execute(update(Event).where(Event.id == e["id"]).values(photos_enabled=False))  # tắt không qua API
        db.add(FaceSearch(event_id=e["id"], member_id=None, matches=1, embedding=PEOPLE["an"], created_at=utcnow() - timedelta(hours=25)))
        db.commit()
    out = event_photos.cleanup()
    assert out["event_faces"] == 2 and out["query_vectors"] == 1


# ------------------------------------------------------------------ thư viện công khai


def test_thu_vien_chi_co_anh_nho_va_xem_truoc_khong_lo_anh_goc(admin, client, r2, face):
    e = make_event(admin)
    assert client.get(f"/api/events/{e['slug']}/photos").status_code == 404  # chưa bật thư viện
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30)], "Gala")
    _upload(admin, r2, e["id"], [(30, 30, 200)], "Phiên sáng")
    d = client.get(f"/api/events/{e['slug']}/photos").json()
    assert d["total"] == 3 and d["search_block"] == "" and "price" not in d
    assert d["categories"] == [{"name": "Phiên sáng", "count": 1}, {"name": "Gala", "count": 2}]
    assert all("/orig/" not in (i["thumb"] + i["preview"]) for i in d["items"])
    assert client.get(f"/api/events/{e['slug']}/photos?category=Gala").json()["total"] == 2
    assert client.get(f"/api/events/{e['slug']}").json()["photos_enabled"] is True


def test_su_kien_cong_epc_xem_tim_tai_tren_chinh_cong_epc(admin, client, r2, face):
    # sự kiện trang nào xem ảnh ở trang đó: sự kiện của cổng epc chỉ có thư viện trên epc.leadscan.net
    e = make_event(admin, site="epc")
    assert e["site"] == "epc"
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 200, 30)])
    assert client.get(f"/api/events/{e['slug']}/photos", headers=EPC).json()["total"] == 1
    assert client.get(f"/api/events/{e['slug']}/photos").status_code == 404  # không lộ sang leadscan.net
    r = _search(client, e["slug"], (200, 200, 30), EPC)
    assert r.status_code == 200 and r.json()["sure"] == 1, r.text
    assert _search(client, e["slug"], (200, 200, 30)).status_code == 404
    assert client.post(f"/api/events/{e['slug']}/photos/{ids[0]}/download", headers=EPC).status_code == 200
    assert client.post(f"/api/events/{e['slug']}/photos/{ids[0]}/download").status_code == 404


# ------------------------------------------------------------------ tìm bằng selfie (không cần đăng nhập)


def test_khach_khong_dang_nhap_tim_duoc_anh_co_mat_minh(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30), (30, 30, 200), (200, 200, 30)])

    # selfie của "an": có trong ảnh đỏ (an + bình) và vàng (an)
    r = _search(client, e["slug"], (200, 200, 30))
    assert r.status_code == 200, r.text
    got = r.json()
    assert sorted(i["id"] for i in got["items"]) == sorted([ids[0], ids[3]])
    assert all(i["sure"] for i in got["items"]) and got["sure"] == 2
    assert all("/orig/" not in i["preview"] for i in got["items"])
    with dbmod.new_session() as db:
        fs = db.scalars(select(FaceSearch).options(event_photos.undefer(FaceSearch.embedding))).one()
        assert fs.matches == 2 and fs.member_id is None and fs.embedding is None  # không lưu vector selfie
    assert admin.get(f"{EVENTS}/{e['id']}/photos").json()["stats"]["searches"] == 1


def test_khong_co_mat_anh_hong_het_han_va_gioi_han_luot_tim(admin, client, r2, face, monkeypatch):
    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])
    r = _search(client, e["slug"], (120, 120, 120))
    assert r.status_code == 422 and "Không thấy khuôn mặt" in r.json()["detail"]
    assert client.post(f"/api/events/{e['slug']}/photos/search", json={"image": "x" * 200}).status_code == 400

    _enable(admin, e["id"], face_search_until="2020-01-01")
    r = _search(client, e["slug"], (200, 200, 30))
    assert r.status_code == 403 and "hết hạn" in r.json()["detail"]
    assert "hết hạn" in client.get(f"/api/events/{e['slug']}/photos").json()["search_block"]

    _enable(admin, e["id"])
    monkeypatch.setenv("LEADSCAN_FACE_SEARCH_PER_HOUR", "3")
    from app.config import get_settings

    get_settings.cache_clear()
    # 3 lượt/IP/giờ: lượt "không thấy khuôn mặt" ở trên đã tính (ảnh hỏng / hết hạn bị chặn trước, không tính)
    assert _search(client, e["slug"], (200, 200, 30)).status_code == 200
    assert _search(client, e["slug"], (200, 200, 30)).status_code == 200
    assert _search(client, e["slug"], (200, 200, 30)).status_code == 429


# ------------------------------------------------------------------ tải ảnh gốc (miễn phí, không cần đăng nhập)


def test_tai_anh_goc_mien_phi_khong_can_dang_nhap(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30)])
    for _ in range(2):
        r = client.post(f"/api/events/{e['slug']}/photos/{ids[0]}/download")
        assert r.status_code == 200, r.text
        d = r.json()
        assert set(d) == {"url"}
        assert d["url"].startswith("memory://get/SUKIEN/anh/") and "/orig/" in d["url"] and "attachment" in d["url"]
    assert _photo(ids[0]).downloads == 2
    assert admin.get(f"{EVENTS}/{e['id']}/photos").json()["stats"]["downloads"] == 2
    with dbmod.new_session() as db:
        assert db.scalars(select(WalletTransaction).where(WalletTransaction.kind == "photo")).all() == []

    # ảnh của sự kiện khác / chưa đăng xong → 404
    other = make_event(admin, title="Sự kiện khác")
    _enable(admin, other["id"])
    assert client.post(f"/api/events/{other['slug']}/photos/{ids[0]}/download").status_code == 404
    _enable(admin, e["id"], photos_enabled=False)
    assert client.post(f"/api/events/{e['slug']}/photos/{ids[0]}/download").status_code == 404


def test_gioi_han_luot_tai_moi_ip(admin, client, r2, face, monkeypatch):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
    monkeypatch.setenv("LEADSCAN_PHOTO_DOWNLOADS_PER_HOUR", "2")
    from app.config import get_settings

    get_settings.cache_clear()
    for _ in range(2):
        assert client.post(f"/api/events/{e['slug']}/photos/{ids[0]}/download").status_code == 200
    assert client.post(f"/api/events/{e['slug']}/photos/{ids[0]}/download").status_code == 429


# ------------------------------------------------------------------ ảnh lớn


def test_anh_lon_giai_ma_nhanh_van_giu_kich_thuoc_goc_va_xoay_exif(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    img = Image.new("RGB", (4800, 3200), (200, 30, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # máy ảnh cầm dọc: xoay 90°
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, exif=exif)
    b = buf.getvalue()
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "", "files": [{"filename": "doc.jpg", "size": len(b), "sha256": hashlib.sha256(b).hexdigest()}]})
    f = r.json()["files"][0]
    r2.put_bytes(f["upload_url"].split("memory://put/", 1)[1].split("?", 1)[0], b, "image/jpeg")
    admin.post(f"{EVENTS}/{e['id']}/photos/complete", json={"ids": [f["photo_id"]]})
    with dbmod.new_session() as db:
        p = db.get(EventPhoto, f["photo_id"])
        assert (p.status, p.width, p.height, p.face_count) == ("done", 3200, 4800, 2)
        assert Image.open(io.BytesIO(r2.get_bytes(p.thumb_key))).size == (320, 480)
        sizes = sorted(fc.size_px for fc in db.scalars(select(EventPhotoFace).where(EventPhotoFace.photo_id == p.id)))
        assert sizes[0] > 3200 // 6 - 20  # khung mặt quy về pixel ảnh gốc
