"""Ảnh sự kiện lấy từ Google Drive (dán link thư mục) + tải cả thư mục từ máy (chia mục theo thư mục con).

Drive được giả lập bằng FakeDrive (cây thư mục trong bộ nhớ); HttpDrive được thử riêng với httpx.MockTransport.
"""

import hashlib
import io
import os

import httpx
import pytest
from PIL import Image
from sqlalchemy import select
from test_event_photos import EVENTS, _enable, _jpeg, _upload, face  # noqa: F401 (face: fixture)
from test_events import make_event, r2  # noqa: F401 (r2: fixture)

from app import db as dbmod
from app.models_events import Event
from app.models_photos import EventPhoto, EventPhotoSource
from app.services import event_photo_sources as src
from app.services import gdrive

FOLDER = gdrive.FOLDER
ROOT = "1AbCdEfGhIjKlMnOpQrStUv"
URL = f"https://drive.google.com/drive/folders/{ROOT}?usp=sharing"


class FakeDrive:
    """Cây thư mục: {folder_id: [tệp | thư mục]}. Tệp: {id, name, mimeType, data}."""

    def __init__(self):
        self.tree: dict[str, list[dict]] = {}
        self.names = {ROOT: "Ảnh sự kiện EPC"}
        self.blobs: dict[str, bytes] = {}
        self.downloads: list[str] = []
        self.shared = True
        self.flaky = 0  # số lần download đầu tiên báo DriveRetry
        self.no_sha: set[str] = set()
        self.keys: dict[str, str] = {}  # tệp chia sẻ link kiểu cũ: mã tệp → resourceKey riêng của tệp
        self.deny: str = ""  # khác "" → mọi lần tải bị từ chối với thông báo này (403)
        self.block_after: int | None = None  # tải được bấy nhiêu ảnh thì Google "tạm chặn" (403 forbidden)

    def add_folder(self, parent: str, fid: str, name: str):
        self.tree.setdefault(parent, []).append({"id": fid, "name": name, "mimeType": FOLDER})
        self.names[fid] = name
        self.tree.setdefault(fid, [])

    def add_file(self, parent: str, fid: str, name: str, data: bytes, mime: str = "image/jpeg"):
        self.tree.setdefault(parent, []).append({"id": fid, "name": name, "mimeType": mime})
        self.blobs[fid] = data

    def get(self, file_id, fields, resource_key=""):
        if not self.shared or file_id not in self.names and file_id not in self.blobs:
            raise gdrive.DriveError("Không tìm thấy thư mục / ảnh, hoặc chưa chia sẻ.", 404)
        if file_id in self.names:
            return {"id": file_id, "name": self.names[file_id], "mimeType": FOLDER}
        return {"id": file_id, "name": "x.jpg", "mimeType": "image/jpeg"}

    def children(self, folder_id, page_token="", resource_key=""):
        if not self.shared:
            raise gdrive.DriveError("Không có quyền xem.", 403)
        items = self.tree.get(folder_id, [])
        start = int(page_token or 0)
        page = items[start:start + 2]  # trang nhỏ để thử phân trang
        out = []
        for f in page:
            d = {k: f[k] for k in ("id", "name", "mimeType")}
            if f["id"] in self.keys:
                d["resourceKey"] = self.keys[f["id"]]
            if f["mimeType"] != FOLDER:
                data = self.blobs[f["id"]]
                d["size"] = str(len(data))
                if f["id"] not in self.no_sha:
                    d["sha256Checksum"] = hashlib.sha256(data).hexdigest()
            out.append(d)
        nxt = start + 2
        return {"files": out, **({"nextPageToken": str(nxt)} if nxt < len(items) else {})}

    def download(self, file_id, max_bytes, resource_key=""):
        if self.deny:
            raise gdrive.DriveError(self.deny, 403, definitive=self.deny in gdrive.DOWNLOAD_REASONS.values())
        if self.block_after is not None and len(self.downloads) >= self.block_after:
            raise gdrive.DriveError("Google không cho tải ảnh này (Google: forbidden).", 403)
        if resource_key != self.keys.get(file_id, ""):  # thiếu / sai khoá của tệp → Google từ chối
            raise gdrive.DriveError("Google không cho tải ảnh này (Google: forbidden).", 403)
        if self.flaky:
            self.flaky -= 1
            raise gdrive.DriveRetry("Google Drive đang giới hạn tốc độ (429).")
        data = self.blobs[file_id]
        if len(data) > max_bytes:
            raise gdrive.DriveError("Ảnh quá lớn.", 413)
        self.downloads.append(file_id)
        return data


@pytest.fixture
def drive():
    d = FakeDrive()
    gdrive.set_fake(d)
    yield d
    gdrive.set_fake(None)


def _tree(d: FakeDrive) -> FakeDrive:
    """Gốc: 2 ảnh + 1 video; "Phiên sáng": 2 ảnh; "Gala/Sân khấu": 1 ảnh (thư mục cấp 2 → vẫn mục "Gala")."""
    d.add_file(ROOT, "f_root1", "IMG_1.jpg", _jpeg((200, 30, 30)))
    d.add_file(ROOT, "f_root2", "IMG_2.JPG", _jpeg((30, 200, 30)))
    d.add_file(ROOT, "f_video", "clip.mp4", b"video", "video/mp4")
    d.add_folder(ROOT, "sub_sang", "Phiên sáng")
    d.add_file("sub_sang", "f_s1", "A.jpg", _jpeg((30, 30, 200)))
    d.add_file("sub_sang", "f_s2", "B.png", _png((200, 200, 30)), "image/png")
    d.add_folder(ROOT, "sub_gala", "Gala")
    d.add_folder("sub_gala", "sub_stage", "Sân khấu")
    d.add_file("sub_stage", "f_g1", "C.jpg", _jpeg((120, 120, 120)))
    return d


def _png(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (900, 600), color).save(buf, "PNG")
    return buf.getvalue()


def _noise_png() -> bytes:
    buf = io.BytesIO()
    Image.frombytes("RGB", (900, 600), os.urandom(900 * 600 * 3)).save(buf, "PNG")
    return buf.getvalue()


def _photos(eid: int) -> list[EventPhoto]:
    with dbmod.new_session() as db:
        out = list(db.scalars(select(EventPhoto).where(EventPhoto.event_id == eid).order_by(EventPhoto.id)))
        for p in out:
            db.expunge(p)
        return out


# ------------------------------------------------------------------ link


@pytest.mark.parametrize("url,fid,rk", [
    (URL, ROOT, ""),
    (f"https://drive.google.com/drive/u/1/folders/{ROOT}", ROOT, ""),
    (f"https://drive.google.com/open?id={ROOT}", ROOT, ""),
    (f"https://drive.google.com/drive/folders/{ROOT}?resourcekey=0-abcDEF_12", ROOT, "0-abcDEF_12"),
    (f"  {ROOT}  ", ROOT, ""),
])
def test_doc_link_thu_muc_drive(url, fid, rk):
    link = gdrive.parse_link(url)
    assert (link.folder_id, link.resource_key) == (fid, rk)


@pytest.mark.parametrize("url", [
    "https://example.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUv",
    f"https://drive.google.com/file/d/{ROOT}/view",
    "https://drive.google.com/drive/my-drive",
    "abc",
])
def test_link_sai_bi_tu_choi(url):
    with pytest.raises(gdrive.DriveError):
        gdrive.parse_link(url)


# ------------------------------------------------------------------ xem trước + lấy ảnh


def test_kiem_tra_thu_muc_truoc_khi_lay(admin, r2, face, drive):
    _tree(drive)
    e = make_event(admin)
    _enable(admin, e["id"])
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/check", json={"url": URL})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["name"] == "Ảnh sự kiện EPC" and c["images"] == 5 and c["new"] == 5 and c["existing"] == 0
    assert c["other"] == 1 and c["root"] == 2
    assert c["subfolders"] == [{"name": "Phiên sáng", "count": 2}, {"name": "Gala", "count": 1}]
    assert drive.downloads == []  # xem trước không tải ảnh nào

    bad = admin.post(f"{EVENTS}/{e['id']}/photos/drive/check", json={"url": "https://example.com/folders/xyz1234567890"})
    assert bad.status_code == 400
    drive.shared = False
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/check", json={"url": URL})
    assert r.status_code == 404 and "chia sẻ" in r.json()["detail"]


def test_lay_anh_tu_drive_chia_muc_theo_thu_muc_con_va_dong_bo_lai(admin, client, r2, face, drive):
    _tree(drive)
    e = make_event(admin)
    _enable(admin, e["id"], photo_categories=["Gala"])
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": URL, "category": "", "split_subfolders": True})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]

    photos = _photos(e["id"])
    assert len(photos) == 5 and {p.status for p in photos} == {"done"} and {p.face_status for p in photos} == {"done"}
    cats = {p.external_id: p.category for p in photos}
    assert cats == {"f_root1": "", "f_root2": "", "f_s1": "Phiên sáng", "f_s2": "Phiên sáng", "f_g1": "Gala"}
    by_ext = {p.external_id: p for p in photos}
    assert by_ext["f_s2"].content_type == "image/png" and by_ext["f_root1"].sha256 == hashlib.sha256(drive.blobs["f_root1"]).hexdigest()
    assert all(p.source_id == sid for p in photos)

    out = admin.get(f"{EVENTS}/{e['id']}/photos").json()
    assert out["gdrive_ready"] is True
    s = out["sources"][0]
    assert (s["status"], s["found"], s["added"], s["skipped"], s["failed"], s["name"]) == ("done", 5, 5, 0, 0, "Ảnh sự kiện EPC")
    # mục mới tự thêm vào sự kiện, mục cũ giữ nguyên thứ tự
    assert out["settings"]["photo_categories"] == ["Gala", "Phiên sáng"]
    # thư viện công khai thấy ảnh
    gal = client.get(f"/api/events/{e['slug']}/photos").json()
    assert gal["total"] == 5

    # thêm 1 ảnh trên Drive, xoá 1 ảnh trên Drive → đồng bộ lại: chỉ tải ảnh mới, không xoá ảnh cũ
    drive.add_file("sub_sang", "f_s3", "D.jpg", _jpeg((10, 10, 10)))
    drive.tree[ROOT] = [f for f in drive.tree[ROOT] if f["id"] != "f_root2"]
    drive.downloads.clear()
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/{sid}/sync")
    assert r.status_code == 200, r.text
    assert drive.downloads == ["f_s3"]
    assert len(_photos(e["id"])) == 6
    s = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    assert (s["status"], s["found"], s["added"], s["skipped"]) == ("done", 5, 1, 4)

    # dán lại đúng link = đồng bộ lại (không tạo nguồn thứ 2)
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": f"https://drive.google.com/drive/u/0/folders/{ROOT}"})
    assert r.status_code == 200 and r.json()["id"] == sid
    with dbmod.new_session() as db:
        assert len(db.scalars(select(EventPhotoSource)).all()) == 1

    # bỏ nguồn → ảnh vẫn ở thư viện
    assert admin.delete(f"{EVENTS}/{e['id']}/photos/drive/{sid}").status_code == 200
    photos = _photos(e["id"])
    assert len(photos) == 6 and {p.source_id for p in photos} == {None}


def test_anh_da_tai_len_tu_may_thi_drive_bo_qua_va_khong_chia_muc(admin, r2, face, drive):
    _tree(drive)
    e = make_event(admin)
    _enable(admin, e["id"])
    _upload(admin, r2, e["id"], [(200, 30, 30)])  # trùng nội dung với f_root1
    drive.no_sha.add("f_s1")  # Drive không trả mã SHA → tải về rồi mới biết
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": URL, "category": "Gala", "split_subfolders": False})
    assert r.status_code == 200, r.text
    photos = _photos(e["id"])
    assert len(photos) == 5
    assert {p.category for p in photos if p.external_id} == {"Gala"}
    assert "f_root1" not in drive.downloads and "f_s1" in drive.downloads
    s = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    assert (s["found"], s["added"], s["skipped"]) == (5, 4, 1)
    # mục không có trong sự kiện → 400
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": URL, "category": "Không có"})
    assert r.status_code == 400


def test_anh_qua_lon_va_drive_loi_tam(admin, r2, face, drive, monkeypatch):
    _tree(drive)
    drive.blobs["f_s2"] = _noise_png()  # ảnh nhiễu ~1.6 MB, các ảnh khác vài chục KB
    monkeypatch.setattr(src, "_max_bytes", lambda: len(drive.blobs["f_s2"]) - 1)
    e = make_event(admin)
    _enable(admin, e["id"])
    c = admin.post(f"{EVENTS}/{e['id']}/photos/drive/check", json={"url": URL}).json()
    assert (c["oversize"], c["new"]) == (1, 4)
    drive.flaky = 1  # lượt đầu Drive báo 429 → (eager) đánh dấu lỗi, ảnh đã lấy giữ nguyên
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": URL})
    s = r.json()
    assert r.status_code == 200
    out = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    assert out["status"] == "failed" and "giới hạn" in out["error"]
    # đồng bộ lại: lấy nốt, ảnh quá cỡ báo lỗi riêng
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/{s['id']}/sync")
    out = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    big = [f for f in out["failures"] if "MB" in f["error"]]
    assert out["status"] == "done" and out["failed"] == 1 and big[0]["name"] == "Phiên sáng/B.png"
    assert len(_photos(e["id"])) == 4


def test_lay_anh_chia_nhieu_luot(admin, r2, face, drive, monkeypatch):
    """Mỗi lượt worker có hạn thời gian → còn ảnh thì tự xếp hàng lượt tiếp (eager: chạy nối tiếp)."""
    _tree(drive)
    calls = []
    real = src.run
    monkeypatch.setattr(src, "run", lambda sid, budget=0: calls.append(sid) or real(sid, budget=0))  # mỗi lượt chỉ 1 ảnh
    e = make_event(admin)
    _enable(admin, e["id"])
    admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": URL})
    assert len(_photos(e["id"])) == 5 and len(calls) == 5


def test_chua_cau_hinh_api_key(admin, r2):
    e = make_event(admin)
    _enable(admin, e["id"])
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/check", json={"url": URL})
    assert r.status_code == 503 and "LEADSCAN_GDRIVE_API_KEY" in r.json()["detail"]
    assert admin.get(f"{EVENTS}/{e['id']}/photos").json()["gdrive_ready"] is False


def test_cong_epc_khong_dung_duoc_su_kien_trang_khac(admin, r2, drive):
    from test_event_photos import EPC

    e = make_event(admin)  # sự kiện leadscan.net
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/check", json={"url": URL}, headers=EPC)
    assert r.status_code == 404


# ------------------------------------------------------------------ HttpDrive: lỗi Google → thông báo dễ hiểu


def _http(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(gdrive.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(gdrive.time, "sleep", lambda s: None)
    return gdrive.HttpDrive("KEY")


def test_http_drive_thu_lai_khi_bi_gioi_han_toc_do(monkeypatch):
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        if len(calls) < 3:
            return httpx.Response(403, json={"error": {"errors": [{"reason": "userRateLimitExceeded"}]}})
        return httpx.Response(200, json={"id": ROOT, "name": "X", "mimeType": FOLDER})

    d = _http(monkeypatch, handler)
    assert d.get(ROOT, "id,name,mimeType", "0-rk")["name"] == "X"
    assert len(calls) == 3
    assert calls[0].url.params["key"] == "KEY" and calls[0].headers["X-Goog-Drive-Resource-Keys"] == f"{ROOT}/0-rk"


@pytest.mark.parametrize("status,body,code,text", [
    (404, {"error": {"errors": [{"reason": "notFound"}]}}, 404, "chia sẻ"),
    (403, {"error": {"errors": [{"reason": "forbidden"}]}}, 403, "chia sẻ"),
    (400, {"error": {"message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}, 503, "API key"),
    (403, {"error": {"errors": [{"reason": "accessNotConfigured"}]}}, 503, "API key"),
])
def test_http_drive_bao_loi_de_hieu(monkeypatch, status, body, code, text):
    d = _http(monkeypatch, lambda req: httpx.Response(status, json=body))
    with pytest.raises(gdrive.DriveError) as ex:
        d.children(ROOT)
    assert ex.value.status == code and text in str(ex.value)


def test_http_drive_tai_anh_vuot_gioi_han(monkeypatch):
    d = _http(monkeypatch, lambda req: httpx.Response(200, content=b"x" * 3000))
    assert d.download("f1", 5000) == b"x" * 3000
    with pytest.raises(gdrive.DriveError) as ex:
        d.download("f1", 1000)
    assert ex.value.status == 413


# ------------------------------------------------------------------ tải thư mục từ máy: mỗi thư mục con là 1 mục


def test_tai_thu_muc_tu_may_tao_muc_moi(admin, r2, face):
    e = make_event(admin)
    _enable(admin, e["id"], photo_categories=["Gala"])
    b = _jpeg((200, 30, 30))
    files = [{"filename": "a.jpg", "size": len(b), "sha256": hashlib.sha256(b).hexdigest()}]
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "  Phiên   chiều ", "create_category": True, "files": files})
    assert r.status_code == 200, r.text
    assert r.json()["categories"] == ["Gala", "Phiên chiều"]
    with dbmod.new_session() as db:
        assert db.scalars(select(EventPhoto.category)).all() == ["Phiên chiều"]
    # không bật create_category → mục lạ vẫn bị từ chối
    r = admin.post(f"{EVENTS}/{e['id']}/photos/init", json={"category": "Lạ", "files": files})
    assert r.status_code == 400


# ------------------------------------------------------------------ lỗi 403 khi tải ảnh (thư mục vẫn xem được)


def test_tai_anh_dung_khoa_rieng_cua_tung_tep(admin, r2, face, drive):
    """Thư mục chia sẻ link kiểu cũ: mỗi tệp có resourceKey riêng — tải phải gửi khoá của tệp, không phải của thư mục."""
    _tree(drive)
    drive.keys = {"f_root1": "0-keyA", "f_s1": "0-keyB"}
    e = make_event(admin)
    _enable(admin, e["id"])
    r = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": f"{URL}&resourcekey=0-folderKey"})
    assert r.status_code == 200, r.text
    s = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    assert (s["status"], s["added"], s["failed"]) == ("done", 5, 0)


def test_moi_anh_bi_tu_choi_thi_dung_som_va_bao_1_loi(admin, r2, face, drive):
    _tree(drive)
    for i in range(6):
        drive.add_file(ROOT, f"f_more{i}", f"M{i}.jpg", _jpeg((i * 30, 40, 90)))
    drive.deny = gdrive.DOWNLOAD_REASONS["cannotDownloadFile"]
    e = make_event(admin)
    _enable(admin, e["id"])
    sid = admin.post(f"{EVENTS}/{e['id']}/photos/drive/import", json={"url": URL}).json()["id"]
    s = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    assert s["status"] == "failed" and "tắt quyền tải xuống" in s["error"]
    assert s["found"] == 11 and s["added"] == 0 and s["failed"] < 11  # dừng sớm, không liệt kê cả 11 ảnh
    # chủ thư mục bật lại quyền tải → đồng bộ lại lấy đủ
    drive.deny = ""
    admin.post(f"{EVENTS}/{e['id']}/photos/drive/{sid}/sync")
    s = admin.get(f"{EVENTS}/{e['id']}/photos").json()["sources"][0]
    assert (s["status"], s["added"], s["failed"], s["error"]) == ("done", 11, 0, "")


@pytest.mark.parametrize("body,text", [
    ({"error": {"errors": [{"reason": "cannotDownloadFile"}]}}, "tắt quyền tải xuống"),
    ({"error": {"errors": [{"reason": "forbidden"}]}}, "Google: forbidden"),
])
def test_http_drive_tai_anh_bi_tu_choi_bao_ly_do(monkeypatch, body, text):
    d = _http(monkeypatch, lambda req: httpx.Response(403, json=body))
    with pytest.raises(gdrive.DriveError) as ex:
        d.download("f1", 5000, "0-k")
    assert ex.value.status == 403 and text in str(ex.value)


def _source(eid: int) -> EventPhotoSource:
    with dbmod.new_session() as db:
        out = db.scalar(select(EventPhotoSource).where(EventPhotoSource.event_id == eid))
        db.expunge(out)
        return out


def test_tai_duoc_vai_anh_roi_bi_google_chan_thi_cho_roi_lay_tiep(admin, r2, face, drive, monkeypatch):
    """Đúng tình huống thật: lấy được 50 ảnh rồi các ảnh sau bị 403 → không đánh dấu lỗi từng ảnh mà giữ tiến độ,
    worker chờ rồi lấy tiếp; hết bị chặn thì lấy nốt."""
    _tree(drive)
    drive.block_after = 2
    e = make_event(admin)
    _enable(admin, e["id"])
    with dbmod.new_session() as db:  # tạo nguồn, chưa chạy worker
        ev = db.get(Event, e["id"])
        monkeypatch.setattr(src, "_enqueue", lambda sid: None)
        sid = src.start(db, ev, URL, "", True, None).id

    with pytest.raises(gdrive.DriveThrottled) as ex:
        src.run(sid)
    assert ex.value.progressed is True and "tạm chặn" in str(ex.value)
    s = _source(e["id"])
    assert (s.status, s.found, s.added, s.failed, s.failures) == ("running", 5, 2, 0, [])
    assert len(_photos(e["id"])) == 2

    # lượt sau vẫn bị chặn ngay từ ảnh đầu → không lấy thêm được (progressed False), vẫn không ghi lỗi từng ảnh
    with pytest.raises(gdrive.DriveThrottled) as ex:
        src.run(sid)
    assert ex.value.progressed is False and _source(e["id"]).failed == 0

    drive.block_after = None  # Google gỡ chặn
    assert src.run(sid) is False
    s = _source(e["id"])
    assert (s.status, s.added, s.failed, s.error) == ("done", 5, 0, "")
    assert len(_photos(e["id"])) == 5


def test_worker_bi_chan_thi_hen_gio_chay_lai(admin, r2, face, drive, monkeypatch):
    """Không eager: bị chặn sau khi đã lấy được ảnh → xếp lượt mới sau 5 phút, ghi lý do cho admin, cleanup không chạy trùng."""
    from app import worker

    _tree(drive)
    drive.block_after = 1
    e = make_event(admin)
    _enable(admin, e["id"])
    with dbmod.new_session() as db:
        ev = db.get(Event, e["id"])
        monkeypatch.setattr(src, "_enqueue", lambda sid: None)
        sid = src.start(db, ev, URL, "", False, None).id
    later = []
    monkeypatch.setattr(worker.import_photo_source_task, "apply_async", lambda args, countdown=None, **kw: later.append((args, countdown)))
    monkeypatch.setattr(worker, "get_settings", lambda: type("S", (), {"celery_eager": False})())
    worker.import_photo_source_task.run(sid)
    assert later == [((sid,), 300)]
    s = _source(e["id"])
    assert s.status == "running" and "5 phút" in s.error and s.added == 1
    assert src.cleanup() == 0  # đang chờ có hẹn giờ → không coi là kẹt


# ------------------------------------------------------------------ Google chặn truy cập tự động + service account

SORRY = (b"<html><head><title>Sorry...</title></head><body>We're sorry... but your computer or network may be sending "
         b"automated queries. <a href='https://www.google.com/sorry/index'>more</a></body></html>")


def test_http_drive_trang_chan_tu_dong_la_bi_chan_tam(monkeypatch):
    page = {"body": SORRY}
    d = _http(monkeypatch, lambda req: httpx.Response(403, content=page["body"], headers={"content-type": "text/html"}))
    with pytest.raises(gdrive.DriveThrottled):
        d.download("f1", 5000)
    # trang 403 HTML khác (không phải trang chặn) → lỗi quyền, kèm tiêu đề trang để biết lý do
    page["body"] = b"<html><title>Error 403 (Forbidden)!!1</title></html>"
    with pytest.raises(gdrive.DriveError) as ex:
        d.download("f1", 5000)
    assert "Error 403 (Forbidden)" in str(ex.value)


def test_bi_chan_tu_dong_ngay_anh_dau_van_cho_khong_ghi_loi_tung_anh(admin, r2, face, drive, monkeypatch):
    _tree(drive)
    e = make_event(admin)
    _enable(admin, e["id"])
    with dbmod.new_session() as db:
        ev = db.get(Event, e["id"])
        monkeypatch.setattr(src, "_enqueue", lambda sid: None)
        sid = src.start(db, ev, URL, "", False, None).id
    real = drive.download
    blocked = {"on": True}

    def download(file_id, max_bytes, resource_key=""):
        if blocked["on"]:
            raise gdrive.DriveThrottled("Google tạm chặn truy cập tự động", progressed=False)
        return real(file_id, max_bytes, resource_key)

    monkeypatch.setattr(drive, "download", download)
    with pytest.raises(gdrive.DriveThrottled) as ex:
        src.run(sid)
    s = _source(e["id"])
    assert ex.value.progressed is False and (s.status, s.found, s.failed, s.failures) == ("running", 5, 0, [])
    blocked["on"] = False
    assert src.run(sid) is False
    assert (_source(e["id"]).status, _source(e["id"]).added) == ("done", 5)


def _sa_info():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    return key.public_key(), {"type": "service_account", "client_email": "anh@leadscan-anh.iam.gserviceaccount.com",
                              "private_key": pem, "token_uri": "https://evil.example/token"}


def test_service_account_ky_jwt_xin_token_va_goi_drive_co_dang_nhap(monkeypatch):
    import base64
    import json
    from urllib.parse import parse_qs

    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    pub, info = _sa_info()
    tokens, calls = [], []

    def handler(req: httpx.Request):
        if req.url.host == "oauth2.googleapis.com":  # không dùng token_uri trong tệp JSON
            form = parse_qs(req.content.decode())
            head, claims, sig = form["assertion"][0].split(".")
            pad = lambda x: x + "=" * (-len(x) % 4)  # noqa: E731
            pub.verify(base64.urlsafe_b64decode(pad(sig)), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
            c = json.loads(base64.urlsafe_b64decode(pad(claims)))
            assert c["iss"] == info["client_email"] and c["scope"].endswith("drive.readonly") and c["aud"] == gdrive.TOKEN_URL
            tokens.append(f"tok{len(tokens) + 1}")
            return httpx.Response(200, json={"access_token": tokens[-1], "expires_in": 3600})
        calls.append(req)
        if req.headers["Authorization"] == "Bearer tok1" and len(calls) == 2:
            return httpx.Response(401, json={"error": {"errors": [{"reason": "authError"}]}})  # token bị thu hồi → xin lại
        return httpx.Response(200, json={"id": ROOT, "name": "X", "mimeType": FOLDER})

    real = httpx.Client
    monkeypatch.setattr(gdrive.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    d = gdrive.HttpDrive(sa=gdrive.ServiceAccount(info))
    assert d.get(ROOT, "id,name")["name"] == "X"
    assert calls[0].headers["Authorization"] == "Bearer tok1" and "key" not in calls[0].url.params
    assert d.get(ROOT, "id,name")["name"] == "X"  # lần 2: 401 → xin token mới → thành công
    assert tokens == ["tok1", "tok2"] and calls[-1].headers["Authorization"] == "Bearer tok2"


def test_cau_hinh_service_account(monkeypatch, tmp_path):
    import json

    _, info = _sa_info()
    f = tmp_path / "sa.json"
    f.write_text(json.dumps(info), encoding="utf-8")
    cfg = type("S", (), {"gdrive_service_account": str(f), "gdrive_api_key": "KEY"})()
    monkeypatch.setattr(gdrive, "get_settings", lambda: cfg)
    gdrive._sa_cache.clear()
    c = gdrive.client()
    assert isinstance(c, gdrive.HttpDrive) and c.sa is not None and gdrive.configured()
    assert gdrive.account_email() == info["client_email"]
    cfg.gdrive_service_account = json.dumps(info)  # nội dung JSON 1 dòng cũng được
    assert gdrive.client().sa.email == info["client_email"]
    cfg.gdrive_service_account = "{khong phai json"
    with pytest.raises(gdrive.DriveError) as ex:
        gdrive.client()
    assert ex.value.status == 503
    gdrive._sa_cache.clear()
