"""Video (.mp4 / .webm) chèn vào thân bài viết, lưu trên Cloudflare R2, thư mục article-videos/.

Luồng (admin soạn bài):
  1. init     : khai báo tên + dung lượng → trả link PUT ký sẵn lên R2 (trình duyệt gửi thẳng, không qua Nginx / VPS)
  2. (trình duyệt PUT tệp lên R2)
  3. complete : kiểm tra chữ ký định dạng (chỉ đọc vài byte đầu) → chuyển sang article-videos/<id>.<ext>
               → trả đường dẫn công khai /api/articles/videos/<id>.<ext> để chèn vào <video src>
  4. công khai: GET /api/articles/videos/<id>.<ext> chuyển hướng (302) sang link R2 ký sẵn — R2 tự lo
               Range (tua video, Safari / iPhone bắt buộc) và tải luồng, VPS không phải chuyển dữ liệu video.
Không chuyển mã: nên xuất video H.264 (MP4) để xem được trên mọi trình duyệt.
"""

from __future__ import annotations

import re
import uuid

from fastapi import HTTPException

from app.config import get_settings
from app.services import storage
from app.services.attachments import _require_storage

VIDEO_TYPES = {"mp4": "video/mp4", "webm": "video/webm"}
PREFIX = "article-videos"
PUBLIC_PATH = "/api/articles/videos"
NAME_RE = re.compile(r"^([0-9a-f]{32})\.(mp4|webm)$")
URL_TTL = 6 * 3600  # giây — hạn link R2 ký sẵn; trang chuyển hướng được cache ngắn hơn nhiều


def _ext(filename: str) -> str:
    return filename.rpartition(".")[2].lower() if "." in filename else ""


def _max_bytes() -> int:
    return get_settings().article_video_max_mb * 1024 * 1024


def _looks_like(ext: str, head: bytes) -> bool:
    if ext == "mp4":  # hộp ISO BMFF đầu tiên là "ftyp"
        return len(head) >= 12 and head[4:8] == b"ftyp"
    return head[:4] == b"\x1a\x45\xdf\xa3"  # webm (Matroska / EBML)


def init_upload(filename: str, size: int) -> dict:
    """→ {upload_id, upload_url, content_type}. Sai loại / quá dung lượng → 400; chưa cấu hình R2 → 503."""
    _require_storage()
    ext = _ext(filename)
    if ext not in VIDEO_TYPES:
        raise HTTPException(400, "Video chỉ nhận tệp MP4 hoặc WebM.")
    if size <= 0:
        raise HTTPException(400, "Tệp rỗng.")
    if size > _max_bytes():
        raise HTTPException(400, f"Video tối đa {get_settings().article_video_max_mb} MB. Hãy nén / cắt ngắn video rồi tải lại.")
    uid = uuid.uuid4().hex
    ctype = VIDEO_TYPES[ext]
    key = f"{PREFIX}/upload/{uid}.{ext}"
    return {"upload_id": f"{uid}.{ext}", "upload_url": storage.backend().presign_put(key, ctype, expires=3600), "content_type": ctype, "expires_in": 3600}


def complete_upload(upload_id: str) -> dict:
    """Video đã lên R2 → kiểm tra → chuyển vào thư mục công khai → {url}."""
    _require_storage()
    m = NAME_RE.fullmatch(upload_id or "")
    if not m:
        raise HTTPException(400, "Mã tải lên không hợp lệ.")
    ext = m.group(2)
    st = storage.backend()
    src = f"{PREFIX}/upload/{upload_id}"
    info = st.head(src)
    if info is None:
        raise HTTPException(400, "Chưa thấy video trên kho lưu trữ — vui lòng tải lên lại.")
    if info.size > _max_bytes() or (info.content_type and info.content_type.split(";")[0] != VIDEO_TYPES[ext]):
        st.delete([src])
        raise HTTPException(400, "Video tải lên không khớp loại hoặc vượt dung lượng cho phép.")
    if not _looks_like(ext, st.get_prefix(src, 16)):
        st.delete([src])
        raise HTTPException(400, "Tệp không phải video MP4 / WebM hợp lệ.")
    st.copy(src, f"{PREFIX}/{upload_id}")
    st.delete([src])
    return {"url": f"{PUBLIC_PATH}/{upload_id}"}


def video_url(name: str) -> str:
    """Link R2 ký sẵn để xem video. Không có / sai tên → 404."""
    if not NAME_RE.fullmatch(name) or not storage.configured():
        raise HTTPException(404, "Không tìm thấy video.")
    st = storage.backend()
    key = f"{PREFIX}/{name}"
    if st.head(key) is None:
        raise HTTPException(404, "Không tìm thấy video.")
    return st.presign_get(key, name, inline=True, expires=URL_TTL)
