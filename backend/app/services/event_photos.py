"""Ảnh sự kiện: tải lên, xử lý (ảnh nhỏ, bản xem trước có watermark, nhận diện khuôn mặt), thư viện, tìm bằng selfie,
tải ảnh gốc — tất cả công khai, không cần đăng nhập, miễn phí.

Lưu trên R2 (bucket riêng tư), thư mục SUKIEN/anh/<event_id>/:
  orig/<uid>.<đuôi>     ảnh gốc — chỉ cấp link ký sẵn 60 giây (tải về) khi khách bấm tải
  preview/<uid>.webp    1600px, watermark — xem trên thư viện
  thumb/<uid>.webp      480px — lưới ảnh

Luồng admin: init (khai báo tệp + sha256 → link PUT ký sẵn) → trình duyệt PUT thẳng lên R2 → complete (kiểm tra tệp
trên R2, đưa vào hàng đợi "faces") → worker process(): tạo thumb/preview, gửi ảnh 2048px cho face-svc, lọc khuôn mặt
(nhỏ / mờ / điểm thấp), lưu vector.

Tìm bằng selfie: ai cũng tìm được, trong hạn face_search_until, tối đa cfg.face_search_per_hour lượt/giờ mỗi IP.
Không lưu ảnh selfie, không lưu vector selfie (kết quả trả thẳng về trình duyệt). Tải ảnh gốc: tối đa
cfg.photo_downloads_per_hour lượt/giờ mỗi IP (chống tải hàng loạt), đếm vào EventPhoto.downloads.
So khớp: cosine giữa vector selfie và mọi khuôn mặt của sự kiện (PostgreSQL: toán tử <=> của pgvector), lấy điểm cao
nhất mỗi ảnh; "mở rộng truy vấn" bằng trung bình vector của các mặt khớp chắc nhất để bắt thêm ảnh nghiêng / khác sáng.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import logging
import math
import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import Float, bindparam, delete, func, or_, select, update
from sqlalchemy.orm import Session, undefer

from app.config import get_settings
from app.db import EmbeddingVector, new_session, utcnow
from app.models_events import Event
from app.models_photos import FACE_DIM, EventPhoto, EventPhotoFace, FaceSearch, PhotoDownload
from app.security import add_hit, rate_limited
from app.services import events as ev
from app.services import face_client, storage

log = logging.getLogger("leadscan.event_photos")

PREFIX = "SUKIEN/anh"
TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
THUMB = 480
PREVIEW = 1600
WORK = 2048  # ảnh gửi face-svc (khung phát hiện tối đa 1280px)
MAX_ATTEMPTS = 3
DOWNLOAD_TTL = 60
EXPAND_TOP = 5  # số mặt khớp chắc nhất dùng để mở rộng truy vấn
EXPAND_PENALTY = 0.03  # điểm từ truy vấn mở rộng bị trừ nhẹ (ưu tiên khớp trực tiếp với selfie)
QUERY_MIN_SIZE = 60  # px — mặt trên selfie nhỏ hơn thì yêu cầu chụp gần hơn
MAX_RESULTS = 500


class Retry(RuntimeError):
    """Lỗi tạm (R2 / face-svc) — worker thử lại."""


# ------------------------------------------------------------------ tiện ích


def _require_storage() -> storage.MemoryStorage | storage.R2Storage:
    if not storage.configured():
        raise HTTPException(503, "Chưa cấu hình kho lưu trữ ảnh (Cloudflare R2).")
    return storage.backend()


def _ext(filename: str) -> str:
    return filename.rpartition(".")[2].lower() if "." in filename else ""


def _key(event_id: int, kind: str, uid: str, ext: str) -> str:
    return f"{PREFIX}/{event_id}/{kind}/{uid}.{ext}"


def _uid(p: EventPhoto) -> str:
    return p.original_key.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def _url(key: str, filename: str, ttl: int | None = None) -> str:
    return storage.backend().presign_get(key, filename, True, ttl or get_settings().photo_url_ttl) if key else ""


def item(p: EventPhoto) -> dict:
    """Ảnh trên thư viện: chỉ link ảnh nhỏ / xem trước (không bao giờ có link ảnh gốc)."""
    name = p.filename.rsplit(".", 1)[0] + ".webp"
    return {
        "id": p.id,
        "category": p.category,
        "width": p.width,
        "height": p.height,
        "thumb": _url(p.thumb_key, name),
        "preview": _url(p.preview_key, name),
    }


def _normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


# ------------------------------------------------------------------ admin: tải lên

MAX_CATEGORIES = 50


def clean_category(name: str) -> str:
    return " ".join(str(name or "").split())[:60]


def ensure_category(e: Event, name: str, create: bool) -> str:
    """Mục ảnh hợp lệ của sự kiện. create=True (tải thư mục chia theo thư mục con / lấy từ Drive) → mục chưa có thì
    thêm vào danh sách mục của sự kiện (tối đa MAX_CATEGORIES). Trả tên mục đã chuẩn hoá; "" = không chia mục."""
    name = clean_category(name)
    if not name:
        return ""
    cats = list(e.photo_categories or [])
    if name in cats:
        return name
    if not create:
        raise HTTPException(400, "Mục ảnh không có trong danh sách mục của sự kiện.")
    if len(cats) >= MAX_CATEGORIES:
        raise HTTPException(400, f"Sự kiện đã có {MAX_CATEGORIES} mục ảnh — không thêm được mục mới.")
    e.photo_categories = [*cats, name]  # gán list mới để SQLAlchemy biết cột JSON đã đổi
    return name


def init_batch(db: Session, e: Event, files: list[dict], category: str, admin_id: int | None, create_category: bool = False) -> list[dict]:
    """files: [{filename, size, sha256}] → mỗi tệp {sha256, photo_id, upload_url, content_type} hoặc {sha256, duplicate}."""
    st = _require_storage()
    cfg = get_settings()
    category = ensure_category(e, category, create_category)
    shas = [str(f.get("sha256", "")).lower() for f in files]
    existing = {p.sha256: p for p in db.scalars(select(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.sha256.in_(shas)))}
    out: list[dict] = []
    seen: set[str] = set()
    for f, sha in zip(files, shas):
        name = str(f.get("filename", "")).strip()[-200:] or "anh.jpg"
        ext = _ext(name)
        size = int(f.get("size") or 0)
        if ext not in TYPES:
            out.append({"sha256": sha, "error": "Chỉ nhận ảnh JPG, PNG hoặc WebP."})
            continue
        if not SHA_RE.match(sha):
            out.append({"sha256": sha, "error": "Thiếu mã kiểm tra tệp."})
            continue
        if size <= 0 or size > cfg.photo_max_mb * 1024 * 1024:
            out.append({"sha256": sha, "error": f"Ảnh rỗng hoặc lớn hơn {cfg.photo_max_mb} MB."})
            continue
        if sha in seen:
            out.append({"sha256": sha, "duplicate": True})
            continue
        seen.add(sha)
        p = existing.get(sha)
        if p and p.status != "uploading":
            out.append({"sha256": sha, "duplicate": True, "photo_id": p.id})
            continue
        if p is None:  # chưa có; có rồi mà còn "uploading" (lần trước bỏ dở) → cấp lại link cho đúng bản ghi đó
            uid = uuid.uuid4().hex
            p = EventPhoto(
                event_id=e.id, category=category, filename=name, sha256=sha, size=size, content_type=TYPES[ext],
                original_key=_key(e.id, "orig", uid, "jpg" if ext == "jpeg" else ext), uploaded_by_id=admin_id,
            )
            db.add(p)
            db.flush()
        else:
            p.category, p.filename, p.size, p.content_type = category, name, size, TYPES[ext]
        out.append({"sha256": sha, "photo_id": p.id, "upload_url": st.presign_put(p.original_key, p.content_type), "content_type": p.content_type})
    db.commit()
    return out


def complete(db: Session, e: Event, ids: list[int]) -> dict:
    """Trình duyệt báo đã PUT xong → kiểm tra trên R2 → hàng đợi xử lý."""
    st = _require_storage()
    queued, missing = [], []
    for p in db.scalars(select(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.id.in_(ids), EventPhoto.status == "uploading")):
        info = st.head(p.original_key)
        if info is None or info.size != p.size:
            missing.append(p.id)
            continue
        p.status, p.error, p.attempts, p.face_status, p.face_error = "pending", "", 0, "pending", ""
        queued.append(p.id)
    db.commit()
    _enqueue(queued)
    return {"queued": queued, "missing": missing}


def reindex(db: Session, e: Event, ids: list[int] | None, failed_only: bool) -> int:
    stmt = select(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.status != "uploading")
    if ids:
        stmt = stmt.where(EventPhoto.id.in_(ids))
    if failed_only:
        stmt = stmt.where(or_(EventPhoto.status == "failed", EventPhoto.face_status == "failed"))
    todo = []
    for p in db.scalars(stmt):
        if p.status != "done":
            p.status, p.error = "pending", ""
        p.face_status, p.face_error, p.attempts = "pending", "", 0
        todo.append(p.id)
    db.commit()
    _enqueue(todo)
    return len(todo)


def delete_photos(db: Session, e: Event, ids: list[int]) -> int:
    photos = list(db.scalars(select(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.id.in_(ids))))
    return _delete(db, photos)


def delete_event_photos(db: Session, event_id: int) -> int:
    """Gọi khi xoá sự kiện: xoá ảnh trên R2 + dữ liệu khuôn mặt (lịch sử tải giữ lại để đối soát ví)."""
    return _delete(db, list(db.scalars(select(EventPhoto).where(EventPhoto.event_id == event_id))))


def _delete(db: Session, photos: list[EventPhoto]) -> int:
    if not photos:
        return 0
    pids = [p.id for p in photos]
    keys = [k for p in photos for k in (p.original_key, p.preview_key, p.thumb_key) if k]
    # SQLite khi dev không bật khoá ngoại → tự làm phần ON DELETE
    db.execute(delete(EventPhotoFace).where(EventPhotoFace.photo_id.in_(pids)))
    db.execute(update(PhotoDownload).where(PhotoDownload.photo_id.in_(pids)).values(photo_id=None))
    for p in photos:
        db.delete(p)
    db.commit()
    from app.services import event_files

    event_files.purge(keys)
    return len(pids)


def _enqueue(ids: list[int]) -> None:
    if not ids:
        return
    from app.worker import enqueue, index_event_photo_task

    for pid in ids:
        enqueue(index_event_photo_task, pid)


# ------------------------------------------------------------------ worker: xử lý 1 ảnh


def _open_image(raw: bytes):
    from PIL import Image, ImageOps, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = 120_000_000  # chặn ảnh "bom giải nén" (máy ảnh 100MP vẫn qua)
    try:
        img = Image.open(io.BytesIO(raw))
        size = img.size
        if img.format == "JPEG" and max(size) > WORK:
            # giải mã JPEG ở 1/2, 1/4… độ phân giải (vẫn ≥ 2048px cạnh dài): ảnh 24MP nhanh hơn ~4 lần, ít RAM hơn
            img.draft("RGB", (WORK, round(WORK * min(size) / max(size))) if size[0] >= size[1] else (round(WORK * min(size) / max(size)), WORK))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        return None
    img = ImageOps.exif_transpose(img)
    img = img.convert("RGB") if img.mode != "RGB" else img
    rotated = img.size[0] < img.size[1] and size[0] > size[1] or img.size[0] > img.size[1] and size[0] < size[1]
    img.info["orig_size"] = (size[1], size[0]) if rotated else size  # kích thước ảnh gốc (đã xoay theo EXIF)
    return img


def _fit(img, side: int):
    from PIL import Image

    if max(img.size) <= side:
        return img.copy()
    s = side / max(img.size)
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


def _watermark(img, text: str):
    """Chữ mờ lặp chéo khắp ảnh — đủ để bản xem trước không dùng thay ảnh gốc, vẫn xem rõ mặt người."""
    from PIL import Image, ImageDraw, ImageFont

    if not text:
        return img
    size = max(18, img.width // 22)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:  # Pillow cũ
        font = ImageFont.load_default()
    tile_w, tile_h = int(size * len(text) * 0.75) + size * 3, size * 5
    layer = Image.new("RGBA", (img.width * 2, img.height * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for row, y in enumerate(range(0, layer.height, tile_h)):
        for x in range(-(row % 2) * tile_w // 2, layer.width, tile_w):
            d.text((x, y), text, font=font, fill=(255, 255, 255, 70), stroke_width=1, stroke_fill=(0, 0, 0, 40))
    layer = layer.rotate(25, resample=Image.BICUBIC)
    left, top = (layer.width - img.width) // 2, (layer.height - img.height) // 2
    layer = layer.crop((left, top, left + img.width, top + img.height))
    out = img.convert("RGBA")
    out.alpha_composite(layer)
    return out.convert("RGB")


def _webp(img, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=quality, method=4)  # bản lưu không còn EXIF (có thể lộ toạ độ GPS)
    return buf.getvalue()


@dataclass
class Detected:
    bbox: list[float]
    score: float
    blur: float
    size_px: int
    embedding: list[float]


def detect_faces(img) -> list[Detected]:
    """Gửi ảnh 2048px cho face-svc, lọc mặt nhỏ / mờ / điểm thấp. Khung trả về theo tỉ lệ 0–1."""
    cfg = get_settings()
    work = _fit(img, WORK)
    buf = io.BytesIO()
    work.save(buf, "JPEG", quality=90)
    try:
        res = face_client.embed(buf.getvalue(), "index")
    except face_client.FaceServiceError as e:
        raise Retry(str(e)) from e
    ww, wh = res.get("width") or work.width, res.get("height") or work.height
    to_orig = img.info.get("orig_size", img.size)[0] / ww
    out = []
    for f in res.get("faces", []):
        size_px = int(f.get("size", 0) * to_orig)
        if f.get("score", 0) < cfg.face_min_score or size_px < cfg.face_min_size or f.get("blur", 0) < cfg.face_min_blur:
            continue
        emb = f.get("embedding") or []
        if len(emb) != FACE_DIM:
            continue
        x1, y1, x2, y2 = f["bbox"]
        out.append(Detected(
            bbox=[round(x1 / ww, 4), round(y1 / wh, 4), round(x2 / ww, 4), round(y2 / wh, 4)],
            score=float(f["score"]), blur=float(f.get("blur", 0)), size_px=size_px, embedding=_normalize(emb),
        ))
    return out


def face_until(e: Event) -> date:
    """Hạn tìm bằng selfie: face_search_until, để trống = ngày kết thúc sự kiện + cfg.face_default_days.
    Luôn có hạn → vector khuôn mặt không nằm trong DB vô thời hạn (cleanup xoá sau hạn + face_keep_days)."""
    if e.face_search_until:
        return e.face_search_until
    base = e.ends_at or e.starts_at or e.created_at or utcnow()
    return base.date() + timedelta(days=get_settings().face_default_days)


def face_off_reason(e: Event) -> str:
    """"" = được tạo vector khuôn mặt cho ảnh của sự kiện. Chỉ tạo khi thư viện đang mở, còn hạn tìm, đã bật face-svc."""
    if not e.photos_enabled:
        return "Thư viện ảnh đang tắt — chưa nhận diện khuôn mặt (bật thư viện để nhận diện)."
    if ev.today_vn() > face_until(e):
        return "Đã hết hạn tìm bằng khuôn mặt — không nhận diện (gia hạn để nhận diện lại)."
    if not face_client.configured():
        return "Chưa bật nhận diện khuôn mặt — bấm “Nhận diện lại” sau khi bật."
    return ""


def process(photo_id: int) -> str:
    """Xử lý 1 ảnh, 2 bước độc lập:
      1. đăng ảnh: kiểm tra SHA-256 tệp thật, tạo ảnh nhỏ + bản xem trước → status "done" (hiện trên thư viện);
      2. nhận diện khuôn mặt (chỉ khi thư viện mở, còn hạn, đã bật face-svc) → face_status.
    Lỗi tạm (R2 / face-svc) → Retry; worker thử lại, quá số lần thì mark_failed — lỗi ở bước 2 không gỡ ảnh khỏi thư viện.
    """
    cfg = get_settings()
    with new_session() as db:
        p = db.get(EventPhoto, photo_id)
        if not p or p.status == "uploading":
            return "skip"
        e = db.get(Event, p.event_id)
        publish = p.status != "done" or not p.preview_key
        off = face_off_reason(e) if e else "Sự kiện không còn."
        if not publish and off:
            _faces_off(db, p, off)
            return p.status
        if publish:
            p.status = "processing"
        p.attempts += 1
        db.commit()
        st = storage.backend()
        try:
            raw = st.get_bytes(p.original_key)
        except Exception as ex:  # noqa: BLE001 — R2 lỗi tạm / mất tệp
            raise Retry(f"Không đọc được ảnh gốc trên R2: {ex}") from ex

        if publish and hashlib.sha256(raw).hexdigest() != p.sha256:
            # mã băm trình duyệt khai báo là cơ sở chống trùng → tệp thật phải khớp, sai thì không đăng
            p.status, p.error = "failed", "SHA-256 của tệp trên R2 không khớp mã đã khai báo (tải lên lỗi?) — xoá rồi tải lại ảnh."
            db.commit()
            return p.status
        img = _open_image(raw)
        if img is None:
            if publish:
                p.status, p.error = "failed", "Tệp không phải ảnh hợp lệ."
                db.commit()
            else:
                _faces_off(db, p, "Không đọc được ảnh gốc để nhận diện.")
            return p.status

        if publish:
            uid = _uid(p)
            thumb_key, preview_key = _key(p.event_id, "thumb", uid, "webp"), _key(p.event_id, "preview", uid, "webp")
            try:
                st.put_bytes(thumb_key, _webp(_fit(img, THUMB), 78), "image/webp")
                st.put_bytes(preview_key, _webp(_watermark(_fit(img, PREVIEW), cfg.photo_watermark), 82), "image/webp")
            except Exception as ex:  # noqa: BLE001
                raise Retry(f"Không lưu được ảnh xem trước lên R2: {ex}") from ex
            p.width, p.height = img.info.get("orig_size", img.size)
            p.thumb_key, p.preview_key = thumb_key, preview_key
            p.status, p.error, p.processed_at = "done", "", utcnow()
            p.face_status, p.face_error = "pending", ""
            db.commit()  # ảnh lên thư viện ngay, không chờ nhận diện

        if off:
            _faces_off(db, p, off)
            return p.status
        faces = detect_faces(img)  # face-svc lỗi → Retry (ảnh vẫn ở thư viện)
        db.execute(delete(EventPhotoFace).where(EventPhotoFace.photo_id == p.id))
        db.add_all(
            EventPhotoFace(photo_id=p.id, event_id=p.event_id, bbox=f.bbox, det_score=f.score, blur=f.blur, size_px=f.size_px, embedding=f.embedding)
            for f in faces
        )
        p.face_count, p.face_status, p.face_error = len(faces), "done", ""
        db.commit()
        return p.status


def _faces_off(db: Session, p: EventPhoto, reason: str) -> None:
    db.execute(delete(EventPhotoFace).where(EventPhotoFace.photo_id == p.id))
    p.face_count, p.face_status, p.face_error = 0, "off", reason[:300]
    db.commit()


def mark_failed(photo_id: int, error: str) -> None:
    """Hết lượt thử. Ảnh đã đăng → chỉ đánh dấu lỗi nhận diện, ảnh vẫn hiện trên thư viện."""
    with new_session() as db:
        p = db.get(EventPhoto, photo_id)
        if not p:
            return
        if p.status == "done":
            p.face_status, p.face_error = "failed", error[:300]
        else:
            p.status, p.error = "failed", error[:300]
        db.commit()


def back_to_pending(photo_id: int, error: str) -> None:
    with new_session() as db:
        p = db.get(EventPhoto, photo_id)
        if p and p.status == "processing":
            p.status, p.error = "pending", error[:300]
        elif p and p.status == "done":
            p.face_error = error[:300]
        db.commit()


def sync_faces(db: Session, e: Event) -> int:
    """Sau khi đổi cài đặt thư viện: tắt / hết hạn → xoá vector khuôn mặt ngay; mở lại → đưa ảnh chưa nhận diện vào hàng đợi."""
    reason = face_off_reason(e)
    if not e.photos_enabled or ev.today_vn() > face_until(e):
        db.execute(delete(EventPhotoFace).where(EventPhotoFace.event_id == e.id))
        db.execute(update(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.status == "done")
                   .values(face_count=0, face_status="off", face_error=reason[:300]))
        db.commit()
        return 0
    if reason:  # face-svc chưa bật: giữ nguyên, admin bấm "Nhận diện lại" sau khi bật
        return 0
    todo = list(db.scalars(select(EventPhoto.id).where(EventPhoto.event_id == e.id, EventPhoto.status == "done", EventPhoto.face_status == "off")))
    if todo:
        db.execute(update(EventPhoto).where(EventPhoto.id.in_(todo)).values(face_status="pending", face_error="", attempts=0))
        db.commit()
        _enqueue(todo)
    return len(todo)


# ------------------------------------------------------------------ thư viện công khai


def gallery(db: Session, e: Event, category: str, page: int, per_page: int = 48) -> dict:
    base = select(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.status == "done")
    counts = dict(db.execute(
        select(EventPhoto.category, func.count()).where(EventPhoto.event_id == e.id, EventPhoto.status == "done").group_by(EventPhoto.category)
    ).all())
    total_all = sum(counts.values())
    if category:
        base = base.where(EventPhoto.category == category)
    total = counts.get(category, 0) if category else total_all
    pages = max(1, math.ceil(total / per_page))
    page = min(max(1, page), pages)
    rows = db.scalars(base.order_by(EventPhoto.id).offset((page - 1) * per_page).limit(per_page)).all()
    cats = [{"name": c, "count": counts.get(c, 0)} for c in (e.photo_categories or []) if counts.get(c)]
    return {
        "items": [item(p) for p in rows] if rows else [],
        "total": total,
        "total_all": total_all,
        "page": page,
        "pages": pages,
        "categories": cats,
    }


# ------------------------------------------------------------------ tìm bằng selfie


def search_block_reason(e: Event) -> str:
    """"" = được tìm. Ngược lại là câu giải thích cho khách."""
    if not e.photos_enabled:
        return "Sự kiện chưa mở thư viện ảnh."
    if not face_client.configured():
        return "Tính năng tìm ảnh bằng khuôn mặt chưa bật."
    if ev.today_vn() > face_until(e):
        return "Đã hết hạn tìm ảnh bằng khuôn mặt của sự kiện này."
    return ""


def _ip_key(prefix: str, ip: str) -> str:
    return f"{prefix}:{hashlib.sha256(ip.encode()).hexdigest()[:32]}"


def decode_selfie(data: str) -> bytes:
    """Ảnh selfie gửi dạng base64 (trình duyệt đã thu về ~1024px). Tối đa 3 MB."""
    if "," in data[:100]:
        data = data.split(",", 1)[1]  # bỏ tiền tố data:image/jpeg;base64,
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "Ảnh selfie không hợp lệ.") from None
    if not raw:
        raise HTTPException(400, "Thiếu ảnh selfie.")
    if len(raw) > 3 * 1024 * 1024:
        raise HTTPException(400, "Ảnh selfie quá lớn (tối đa 3 MB).")
    if not (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG") or raw[8:12] == b"WEBP"):
        raise HTTPException(400, "Ảnh selfie chỉ nhận JPG, PNG hoặc WebP.")
    return raw


def _nearest(db: Session, event_id: int, q: list[float], min_sim: float) -> list[tuple[int, int, float]]:
    """[(face_id, photo_id, cosine)] với cosine ≥ min_sim, cao trước."""
    if db.get_bind().dialect.name == "postgresql":
        dist = EventPhotoFace.embedding.op("<=>", return_type=Float)(bindparam("qv", q, type_=EmbeddingVector(FACE_DIM)))
        rows = db.execute(
            select(EventPhotoFace.id, EventPhotoFace.photo_id, dist.label("d"))
            .where(EventPhotoFace.event_id == event_id, EventPhotoFace.hidden.is_(False), dist <= 1 - min_sim)
            .order_by(dist)
            .limit(MAX_RESULTS * 3)
        ).all()
        return [(fid, pid, 1 - float(d)) for fid, pid, d in rows]
    # SQLite (test / chạy thử): tính trong Python
    out = []
    for f in db.scalars(select(EventPhotoFace).options(undefer(EventPhotoFace.embedding)).where(EventPhotoFace.event_id == event_id, EventPhotoFace.hidden.is_(False))):
        s = sum(a * b for a, b in zip(q, f.embedding))
        if s >= min_sim:
            out.append((f.id, f.photo_id, s))
    return sorted(out, key=lambda r: -r[2])[: MAX_RESULTS * 3]


def match(db: Session, event_id: int, q: list[float]) -> dict[int, float]:
    """photo_id → điểm (cosine cao nhất), chỉ ảnh ≥ ngưỡng "có thể"."""
    cfg = get_settings()
    hits = _nearest(db, event_id, q, cfg.face_maybe)
    best: dict[int, float] = {}
    for _, pid, s in hits:
        best[pid] = max(best.get(pid, 0.0), s)
    strong = [fid for fid, _, s in hits if s >= cfg.face_match][:EXPAND_TOP]
    if strong:
        embs = db.scalars(select(EventPhotoFace.embedding).where(EventPhotoFace.id.in_(strong))).all()
        centroid = _normalize([sum(col) for col in zip(q, *[list(e) for e in embs])])
        for _, pid, s in _nearest(db, event_id, centroid, cfg.face_maybe + EXPAND_PENALTY):
            best[pid] = max(best.get(pid, 0.0), s - EXPAND_PENALTY)
    return best


def results(db: Session, e: Event, q: list[float]) -> dict:
    cfg = get_settings()
    best = match(db, e.id, q)
    ranked = sorted(best.items(), key=lambda kv: -kv[1])[:MAX_RESULTS]
    photos = {p.id: p for p in db.scalars(select(EventPhoto).where(EventPhoto.id.in_([pid for pid, _ in ranked]), EventPhoto.status == "done"))}
    items = []
    for pid, s in ranked:
        p = photos.get(pid)
        if p:
            items.append({**item(p), "score": round(s, 3), "sure": s >= cfg.face_match})
    return {"items": items, "sure": sum(1 for i in items if i["sure"]), "maybe": sum(1 for i in items if not i["sure"])}


def search(db: Session, e: Event, image: bytes, ip: str, member_id: int | None = None) -> dict:
    cfg = get_settings()
    reason = search_block_reason(e)
    if reason:
        raise HTTPException(403, reason)
    key = _ip_key("face-search", ip)
    if rate_limited(db, key, cfg.face_search_per_hour, timedelta(hours=1)):
        raise HTTPException(429, f"Bạn đã tìm {cfg.face_search_per_hour} lần trong 1 giờ. Vui lòng thử lại sau.")
    add_hit(db, key)
    db.commit()
    try:
        res = face_client.embed(image, "query")
    except face_client.FaceServiceError:
        log.exception("face-svc lỗi khi tìm bằng selfie")
        raise HTTPException(503, "Hệ thống nhận diện đang bận, vui lòng thử lại sau ít phút.") from None
    faces = [f for f in res.get("faces", []) if f.get("score", 0) >= 0.5 and len(f.get("embedding") or []) == FACE_DIM]
    if not faces:
        raise HTTPException(422, "Không thấy khuôn mặt trong ảnh. Hãy chụp chính diện, đủ sáng, không đeo kính râm.")
    f = max(faces, key=lambda x: x.get("size", 0))
    if f.get("size", 0) < QUERY_MIN_SIZE:
        raise HTTPException(422, "Khuôn mặt trong ảnh quá nhỏ. Hãy chụp gần hơn.")
    if f.get("blur", 0) < cfg.face_min_blur:
        raise HTTPException(422, "Ảnh bị mờ. Hãy giữ chắc máy và chụp lại.")
    out = results(db, e, _normalize(f["embedding"]))
    # chỉ ghi nhật ký (thống kê lượt tìm) — không lưu vector selfie
    db.add(FaceSearch(event_id=e.id, member_id=member_id, matches=len(out["items"]), det_score=float(f["score"]), ip=ip[:64]))
    db.commit()
    return {**out, "many_faces": len(faces) > 1}


# ------------------------------------------------------------------ tải ảnh gốc


def download(db: Session, p: EventPhoto, ip: str) -> dict:
    """Link tải ảnh gốc 60 giây (Content-Disposition: attachment). Miễn phí, không cần đăng nhập."""
    cfg = get_settings()
    st = _require_storage()
    key = _ip_key("photo-dl", ip)
    if rate_limited(db, key, cfg.photo_downloads_per_hour, timedelta(hours=1)):
        raise HTTPException(429, f"Bạn đã tải {cfg.photo_downloads_per_hour} ảnh trong 1 giờ. Vui lòng thử lại sau.")
    add_hit(db, key)
    db.execute(update(EventPhoto).where(EventPhoto.id == p.id).values(downloads=EventPhoto.downloads + 1))
    db.commit()
    return {"url": st.presign_get(p.original_key, p.filename, False, DOWNLOAD_TTL)}


# ------------------------------------------------------------------ dọn dẹp (beat)


def cleanup() -> dict:
    cfg = get_settings()
    now = utcnow()
    out = {"query_vectors": 0, "event_faces": 0, "requeued": 0, "abandoned": 0}
    with new_session() as db:
        # vector selfie còn sót từ bản cũ (bản mới không lưu)
        out["query_vectors"] = db.execute(
            update(FaceSearch).where(FaceSearch.embedding.is_not(None), FaceSearch.created_at < now - timedelta(hours=cfg.face_query_hours)).values(embedding=None)
        ).rowcount or 0
        # vector khuôn mặt chỉ giữ khi thư viện mở và chưa quá hạn tìm + face_keep_days (để trống hạn → hạn mặc định)
        today = ev.today_vn()
        for e in db.scalars(select(Event).where(Event.id.in_(select(EventPhotoFace.event_id).distinct()))).all():
            if not e.photos_enabled:
                reason = "Thư viện ảnh đang tắt — đã xoá dữ liệu khuôn mặt."
            elif today > face_until(e) + timedelta(days=cfg.face_keep_days):
                reason = "Hết hạn tìm bằng khuôn mặt — đã xoá dữ liệu khuôn mặt."
            else:
                continue
            out["event_faces"] += db.execute(delete(EventPhotoFace).where(EventPhotoFace.event_id == e.id)).rowcount or 0
            db.execute(update(EventPhoto).where(EventPhoto.event_id == e.id, EventPhoto.status == "done")
                       .values(face_count=0, face_status="off", face_error=reason))
        # việc kẹt (worker chết / Redis mất việc) → giao lại: đăng ảnh dở hoặc nhận diện dở
        stuck = list(db.scalars(select(EventPhoto.id).where(
            or_(EventPhoto.status.in_(["pending", "processing"]), (EventPhoto.status == "done") & (EventPhoto.face_status == "pending")),
            EventPhoto.updated_at < now - timedelta(minutes=30), EventPhoto.attempts < MAX_ATTEMPTS,
        )))
        # upload bỏ dở quá 1 ngày → xoá bản ghi + tệp
        abandoned = list(db.scalars(select(EventPhoto.id).where(EventPhoto.status == "uploading", EventPhoto.created_at < now - timedelta(days=1))))
        db.commit()
    if stuck:
        with new_session() as db:
            db.execute(update(EventPhoto).where(EventPhoto.id.in_(stuck), EventPhoto.status == "processing").values(status="pending"))
            db.execute(update(EventPhoto).where(EventPhoto.id.in_(stuck)).values(updated_at=now))
            db.commit()
        _enqueue(stuck)
        out["requeued"] = len(stuck)
    if abandoned:
        with new_session() as db:
            out["abandoned"] = _delete(db, list(db.scalars(select(EventPhoto).where(EventPhoto.id.in_(abandoned)))))
    return out


def admin_stats(db: Session, e: Event) -> dict:
    by_status = dict(db.execute(select(EventPhoto.status, func.count()).where(EventPhoto.event_id == e.id).group_by(EventPhoto.status)).all())
    faces = db.scalar(select(func.count()).select_from(EventPhotoFace).where(EventPhotoFace.event_id == e.id)) or 0
    downloads = db.scalar(select(func.coalesce(func.sum(EventPhoto.downloads), 0)).where(EventPhoto.event_id == e.id)) or 0
    searches = db.scalar(select(func.count()).select_from(FaceSearch).where(FaceSearch.event_id == e.id)) or 0
    by_face = dict(db.execute(select(EventPhoto.face_status, func.count()).where(EventPhoto.event_id == e.id, EventPhoto.status == "done")
                              .group_by(EventPhoto.face_status)).all())
    return {
        "by_status": by_status,
        "total": sum(by_status.values()),
        "faces": faces,
        "downloads": int(downloads),
        "searches": searches,
        "by_face": by_face,
        "face_until": face_until(e).isoformat(),
        "face_off": face_off_reason(e),
        "face_ready": face_client.configured(),
        "storage_ready": storage.configured(),
    }
