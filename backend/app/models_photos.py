"""Ảnh sự kiện: thư viện ảnh công khai, tìm ảnh của mình bằng selfie (nhận diện khuôn mặt), tải ảnh gốc miễn phí.

Không cần đăng nhập để xem, tìm hay tải (từ 2026-12-07; trước đó tải ảnh gốc trừ điểm ví).

Event (photos_enabled, face_search_until, photo_categories; photo_price không còn dùng)
  └─ EventPhoto            1 ảnh: bản gốc (R2 riêng tư) + bản xem trước có watermark + ảnh nhỏ; downloads = lượt tải gốc
       └─ EventPhotoFace   1 khuôn mặt trong ảnh: khung (tỉ lệ 0–1), điểm phát hiện, độ nét, vector ArcFace 512 chiều
  PhotoDownload            (cũ) doanh nghiệp đã trả điểm cho ảnh nào — giữ làm lịch sử, không ghi mới
  FaceSearch               nhật ký lượt tìm bằng selfie (member_id NULL = khách không đăng nhập). KHÔNG lưu ảnh selfie,
                           không lưu vector selfie (cột embedding chỉ còn dữ liệu cũ, worker xoá sau 24 giờ).

Vòng đời EventPhoto.status (đăng ảnh): uploading → pending → processing → done (hiện trên thư viện) | failed.
EventPhoto.face_status (nhận diện, độc lập): pending → done | failed | off. Xem services/event_photos.py.
"""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, EmbeddingVector, utcnow

FACE_DIM = 512  # ArcFace (InsightFace buffalo_l / w600k_r50)

# Nhận diện khuôn mặt tách khỏi trạng thái đăng ảnh: face-svc lỗi / thư viện tắt thì ảnh vẫn lên thư viện.
FACE_STATUSES = {
    "pending": "Chờ nhận diện",
    "done": "Đã nhận diện",
    "failed": "Lỗi nhận diện",
    "off": "Không nhận diện",  # thư viện tắt / hết hạn tìm / chưa bật face-svc — không có vector khuôn mặt (xem face_error)
}

PHOTO_STATUSES = {
    "uploading": "Đang tải lên",
    "pending": "Chờ xử lý",
    "processing": "Đang xử lý",
    "done": "Xong",
    "failed": "Lỗi",
}


class EventPhoto(Base):
    __tablename__ = "event_photos"
    __table_args__ = (UniqueConstraint("event_id", "sha256", name="uq_event_photo_sha"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(60), default="")  # tab trên thư viện, vd "Phiên sáng"
    filename: Mapped[str] = mapped_column(String(200))  # tên tệp gốc (tên khi khách tải về)
    sha256: Mapped[str] = mapped_column(String(64))  # chống tải trùng trong cùng sự kiện
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    content_type: Mapped[str] = mapped_column(String(40), default="image/jpeg")
    original_key: Mapped[str] = mapped_column(String(300))  # R2 riêng tư — chỉ cấp link khi đã trừ điểm
    preview_key: Mapped[str] = mapped_column(String(300), default="")  # 1600px, có watermark
    thumb_key: Mapped[str] = mapped_column(String(300), default="")  # 480px
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="uploading", index=True)
    error: Mapped[str] = mapped_column(String(300), default="")
    face_count: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    downloads: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # lượt tải ảnh gốc (miễn phí, công khai)
    face_status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")  # FACE_STATUSES
    face_error: Mapped[str] = mapped_column(String(300), default="", server_default="")
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class EventPhotoFace(Base):
    __tablename__ = "event_photo_faces"

    id: Mapped[int] = mapped_column(primary_key=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("event_photos.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)  # lọc khi tìm
    bbox: Mapped[list] = mapped_column(JSON, default=list)  # [x1, y1, x2, y2] theo tỉ lệ 0–1 của ảnh
    det_score: Mapped[float] = mapped_column(Float, default=0)
    blur: Mapped[float] = mapped_column(Float, default=0)  # phương sai Laplacian — càng lớn càng nét
    size_px: Mapped[int] = mapped_column(Integer, default=0)  # cạnh ngắn của khung mặt trên ảnh gốc
    hidden: Mapped[bool] = mapped_column(default=False)  # khách yêu cầu gỡ → không trả về khi tìm
    embedding: Mapped[list] = mapped_column(EmbeddingVector(FACE_DIM), deferred=True)


class PhotoDownload(Base):
    """Doanh nghiệp đã trả điểm cho ảnh này. unique → bấm 2 lần / 2 người cùng doanh nghiệp không trừ 2 lần."""

    __tablename__ = "photo_downloads"
    __table_args__ = (UniqueConstraint("company_id", "photo_id", name="uq_photo_download"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member_users.id", ondelete="SET NULL"))
    # ảnh bị xoá vẫn giữ dòng (đối soát ví) → SET NULL
    photo_id: Mapped[int | None] = mapped_column(ForeignKey("event_photos.id", ondelete="SET NULL"), index=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), index=True)
    points: Mapped[int] = mapped_column(BigInteger, default=0)
    wallet_tx_id: Mapped[int | None] = mapped_column(ForeignKey("wallet_transactions.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_download_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    downloads: Mapped[int] = mapped_column(Integer, default=1)


class FaceSearch(Base):
    __tablename__ = "face_searches"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member_users.id", ondelete="CASCADE"), index=True)  # NULL = khách không đăng nhập
    matches: Mapped[int] = mapped_column(Integer, default=0)
    det_score: Mapped[float] = mapped_column(Float, default=0)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    # vector selfie — xoá sau 24 giờ (worker leadscan.cleanup_face_data); NULL = đã xoá, chỉ còn nhật ký
    embedding: Mapped[list | None] = mapped_column(EmbeddingVector(FACE_DIM), deferred=True)
