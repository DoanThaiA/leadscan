"""Ảnh sự kiện: tải lên → xử lý (ảnh nhỏ, watermark, khuôn mặt) → thư viện → tìm bằng selfie → tải ảnh gốc trừ điểm.

face-svc được giả lập: ảnh một màu, màu quyết định những ai có mặt trong ảnh (mỗi người 1 vector cố định).
"""

import base64
import hashlib
import io
import math
import random
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select, update
from test_events import REGS, make_event, registration, r2  # noqa: F401 (r2: fixture)

from app import db as dbmod
from app.db import utcnow
from app.models import Company, MemberUser, WalletTransaction
from app.models_events import EventRegistration
from app.models_photos import EventPhoto, EventPhotoFace, FaceSearch, PhotoDownload
from app.services import event_photos, face_client

EVENTS = "/api/admin/events"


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
    body = {"photos_enabled": True, "photo_price": 1000, "face_search_until": None, "photo_categories": ["Phiên sáng", "Gala"]}
    body.update(over)
    r = admin.put(f"{EVENTS}/{eid}/photos/settings", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _upload(admin, r2, eid: int, colors: list, category: str = "") -> list[int]:
    """Giả lập trình duyệt: init → PUT lên R2 (MemoryStorage) → complete. Trả id ảnh."""
    blobs = [_jpeg(c) for c in colors]
    files = [{"filename": f"IMG_{i}.jpg", "size": len(b), "sha256": hashlib.sha256(b).hexdigest()} for i, b in enumerate(blobs)]
    r = admin.post(f"{EVENTS}/{eid}/photos/init", json={"category": category, "files": files})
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
    r = admin.post(f"{EVENTS}/{eid}/photos/complete", json={"ids": ids})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["queued"]) == sorted(ids)
    return ids


def _paid_member(admin, client, slug: str, email: str = "Binh@Gmail.com", site: str = "leadscan") -> TestClient:
    """Đăng ký vé → admin xác nhận đã thanh toán → tài khoản thành viên (mật khẩu = mã đăng ký) đăng nhập."""
    from app.main import app

    r = client.post(f"/api/events/{slug}/register", json=registration(email=email), headers={"X-LeadScan-Site": site})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    with dbmod.new_session() as db:
        rid = db.scalar(select(EventRegistration.id).where(EventRegistration.code == code))
    assert admin.patch(f"{REGS}/{rid}", json={"status": "paid"}).status_code == 200
    m = TestClient(app)
    # cổng c89 / epc: form đăng nhập trong trang ảnh dùng /api/auth/login (tài khoản chung)
    path = "/api/member/auth/login" if site == "leadscan" else "/api/auth/login"
    assert m.post(path, json={"email": email.lower(), "password": code}, headers={"X-LeadScan-Site": site}).status_code == 200
    return m


def _selfie(color) -> str:
    return base64.b64encode(_jpeg(color, (800, 800))).decode()


def _balance(email: str) -> int:
    with dbmod.new_session() as db:
        m = db.scalar(select(MemberUser).where(MemberUser.email == email.lower()))
        return db.get(Company, m.company_id).points_balance


# ------------------------------------------------------------------ admin


def test_tai_len_xu_ly_tao_anh_nho_watermark_va_luu_khuon_mat(admin, r2, face):
    e = make_event(admin)
    s = _enable(admin, e["id"])
    assert s["photo_categories"] == ["Phiên sáng", "Gala"]
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30), (120, 120, 120)], "Gala")

    with dbmod.new_session() as db:
        photos = {p.id: p for p in db.scalars(select(EventPhoto))}
        assert {p.status for p in photos.values()} == {"done"}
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
    assert out["settings"]["photos_enabled"] is True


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
    with dbmod.new_session() as db:
        p = db.get(EventPhoto, ids[0])
        assert p.status == "done" and p.face_count == 0 and "Chưa bật nhận diện" in p.error
    assert client.get(f"/api/events/{e['slug']}/photos").json()["total"] == 1
    assert client.get(f"/api/events/{e['slug']}/photos/me").json()["reason"] == "Tính năng tìm ảnh bằng khuôn mặt chưa bật."

    face_client.set_fake(fake_face)
    try:
        assert admin.post(f"{EVENTS}/{e['id']}/photos/reindex", json={"ids": ids}).json()["queued"] == 1
        with dbmod.new_session() as db:
            assert db.get(EventPhoto, ids[0]).face_count == 2
    finally:
        face_client.set_fake(None)


def test_face_svc_loi_thi_anh_danh_dau_loi(admin, r2):
    def boom(data, mode):
        raise face_client.FaceServiceError("face-svc chết")

    face_client.set_fake(boom)
    try:
        e = make_event(admin)
        _enable(admin, e["id"])
        ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
        with dbmod.new_session() as db:
            p = db.get(EventPhoto, ids[0])
            assert p.status == "failed" and "face-svc chết" in p.error
    finally:
        face_client.set_fake(None)


def test_xoa_anh_xoa_ca_tep_tren_r2(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
    assert any(k.startswith("SUKIEN/anh/") for k in r2.objects)
    assert admin.post(f"{EVENTS}/{e['id']}/photos/delete", json={"ids": ids}).json() == {"deleted": 1}
    assert not any(k.startswith("SUKIEN/anh/") for k in r2.objects)
    with dbmod.new_session() as db:
        assert db.scalars(select(EventPhotoFace)).all() == []


# ------------------------------------------------------------------ thư viện công khai


def test_thu_vien_chi_co_anh_nho_va_xem_truoc_khong_lo_anh_goc(admin, client, r2, face):
    e = make_event(admin)
    assert client.get(f"/api/events/{e['slug']}/photos").status_code == 404  # chưa bật thư viện
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30)], "Gala")
    _upload(admin, r2, e["id"], [(30, 30, 200)], "Phiên sáng")
    d = client.get(f"/api/events/{e['slug']}/photos").json()
    assert d["total"] == 3 and d["price"] == 1000
    assert d["categories"] == [{"name": "Phiên sáng", "count": 1}, {"name": "Gala", "count": 2}]
    assert all("/orig/" not in (i["thumb"] + i["preview"]) for i in d["items"])
    assert client.get(f"/api/events/{e['slug']}/photos?category=Gala").json()["total"] == 2
    assert client.get(f"/api/events/{e['slug']}").json()["photos_enabled"] is True


def test_su_kien_cong_epc_xem_anh_tren_chinh_cong_epc(admin, client, r2, face):
    # sự kiện trang nào xem ảnh ở trang đó: sự kiện của cổng epc chỉ có thư viện trên epc.leadscan.net
    EPC = {"X-LeadScan-Site": "epc"}
    e = make_event(admin, site="epc", grant_membership=True)
    assert e["site"] == "epc"
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 200, 30)])
    assert client.get(f"/api/events/{e['slug']}", headers=EPC).json()["photos_enabled"] is True
    assert client.get(f"/api/events/{e['slug']}/photos", headers=EPC).json()["total"] == 1
    assert client.get(f"/api/events/{e['slug']}/photos").status_code == 404  # không lộ sang leadscan.net
    # khách đăng nhập ngay trên cổng (form trong trang ảnh gọi /api/auth/login) rồi tìm bằng selfie
    m = _paid_member(admin, client, e["slug"], site="epc")
    me = m.get(f"/api/events/{e['slug']}/photos/me", headers=EPC).json()
    assert me["logged_in"] and me["can_search"], me
    r = m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))}, headers=EPC)
    assert r.status_code == 200 and r.json()["sure"] == 1, r.text


# ------------------------------------------------------------------ tìm bằng selfie


def test_khach_da_thanh_toan_tim_duoc_anh_co_mat_minh(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30), (30, 30, 200), (200, 200, 30)])
    m = _paid_member(admin, client, e["slug"])

    me = m.get(f"/api/events/{e['slug']}/photos/me").json()
    assert me["logged_in"] and me["can_search"] and me["balance"] == 500000

    # selfie của "an": có trong ảnh đỏ (an + bình) và vàng (an)
    r = m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))})
    assert r.status_code == 200, r.text
    got = r.json()
    assert sorted(i["id"] for i in got["items"]) == sorted([ids[0], ids[3]])
    assert all(i["sure"] for i in got["items"]) and got["sure"] == 2
    assert all("/orig/" not in i["preview"] for i in got["items"])

    # chuyển trang: lấy lại kết quả không cần selfie
    again = m.get(f"/api/member/events/{e['slug']}/face-search").json()
    assert [i["id"] for i in again["items"]] == [i["id"] for i in got["items"]]
    with dbmod.new_session() as db:
        fs = db.scalars(select(FaceSearch)).one()
        assert fs.matches == 2

    # xoá dữ liệu khuôn mặt của tôi
    assert m.delete(f"/api/member/events/{e['slug']}/face-search").json() == {"deleted": 1}
    assert m.get(f"/api/member/events/{e['slug']}/face-search").json()["none"] is True


def test_khong_co_mat_hoac_chua_dang_ky_thi_khong_tim(admin, client, r2, face):
    from conftest import MEMBER_PW, register

    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])
    m = _paid_member(admin, client, e["slug"])
    r = m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((120, 120, 120))})
    assert r.status_code == 422 and "Không thấy khuôn mặt" in r.json()["detail"]
    assert m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": "x" * 200}).status_code == 400

    # thành viên khác, không có vé sự kiện này
    from app.main import app

    register(client, email="khac@minhan.vn", tax_code="0109999999")
    other = TestClient(app)
    assert other.post("/api/member/auth/login", json={"email": "khac@minhan.vn", "password": MEMBER_PW}).status_code == 200
    me = other.get(f"/api/events/{e['slug']}/photos/me").json()
    assert me["logged_in"] and not me["can_search"] and "đã đăng ký và thanh toán" in me["reason"]
    assert other.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))}).status_code == 403

    # chưa đăng nhập
    anon = client.get(f"/api/events/{e['slug']}/photos/me").json()
    assert anon["logged_in"] is False and anon["can_search"] is False


def test_het_han_tim_va_gioi_han_luot_tim(admin, client, r2, face, monkeypatch):
    e = make_event(admin)
    _enable(admin, e["id"], face_search_until="2020-01-01")
    m = _paid_member(admin, client, e["slug"])
    r = m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))})
    assert r.status_code == 403 and "hết hạn" in r.json()["detail"]

    _enable(admin, e["id"])
    monkeypatch.setenv("LEADSCAN_FACE_SEARCH_PER_HOUR", "2")
    from app.config import get_settings

    get_settings.cache_clear()
    for _ in range(2):
        assert m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))}).status_code == 200
    assert m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))}).status_code == 429


# ------------------------------------------------------------------ tải ảnh gốc trừ điểm


def test_tai_anh_tru_1000_diem_mot_lan_tai_lai_mien_phi(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30), (30, 200, 30)])
    m = _paid_member(admin, client, e["slug"])

    r = m.post(f"/api/member/event-photos/{ids[0]}/download")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["charged"] == 1000 and d["balance"] == 499000
    assert d["url"].startswith("memory://get/SUKIEN/anh/") and "/orig/" in d["url"] and "attachment" in d["url"]

    again = m.post(f"/api/member/event-photos/{ids[0]}/download").json()
    assert again["charged"] == 0 and again["balance"] == 499000
    assert _balance("binh@gmail.com") == 499000
    with dbmod.new_session() as db:
        txs = db.scalars(select(WalletTransaction).where(WalletTransaction.kind == "photo")).all()
        assert [(t.amount, t.balance_after) for t in txs] == [(-1000, 499000)]
        dl = db.scalars(select(PhotoDownload)).one()
        assert dl.downloads == 2 and dl.points == 1000 and dl.wallet_tx_id == txs[0].id

    me = m.get(f"/api/events/{e['slug']}/photos/me").json()
    assert me["downloaded"] == [ids[0]] and me["balance"] == 499000
    res = m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((30, 200, 30))}).json()
    assert {i["id"]: i["downloaded"] for i in res["items"]} == {ids[0]: True, ids[1]: False}


def test_khong_du_diem_thi_khong_tai_duoc(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"], photo_price=600000)
    ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
    m = _paid_member(admin, client, e["slug"])
    r = m.post(f"/api/member/event-photos/{ids[0]}/download")
    assert r.status_code == 400 and "không đủ" in r.json()["detail"]
    assert _balance("binh@gmail.com") == 500000
    with dbmod.new_session() as db:
        assert db.scalars(select(PhotoDownload)).all() == []


def test_chua_dang_nhap_khong_tai_duoc(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    ids = _upload(admin, r2, e["id"], [(200, 30, 30)])
    assert client.post(f"/api/member/event-photos/{ids[0]}/download").status_code == 401


# ------------------------------------------------------------------ dọn dẹp


def test_don_dep_xoa_vector_selfie_va_khuon_mat_het_han(admin, client, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])
    m = _paid_member(admin, client, e["slug"])
    assert m.post(f"/api/member/events/{e['slug']}/face-search", json={"image": _selfie((200, 200, 30))}).status_code == 200
    with dbmod.new_session() as db:
        db.execute(update(FaceSearch).values(created_at=utcnow() - timedelta(hours=25)))
        db.commit()
    out = event_photos.cleanup()
    assert out["query_vectors"] == 1 and out["event_faces"] == 0

    _enable(admin, e["id"], face_search_until="2020-01-01")
    assert event_photos.cleanup()["event_faces"] == 2
    with dbmod.new_session() as db:
        assert db.scalars(select(EventPhoto)).one().status == "done"  # ảnh vẫn giữ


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
