"""Tệp tải về của tài liệu (slide PDF, mẫu, báo cáo) trên Cloudflare R2, bucket riêng tư.

Tải lên (quản trị): init (khai báo tên + dung lượng → link PUT ký sẵn) → trình duyệt PUT thẳng lên R2 → complete (HEAD kiểm lại).
Tải về: cần đăng nhập; tài liệu trả điểm cần đã mở khoá; tối đa cfg.resource_downloads_per_day lượt / tài khoản / ngày;
link GET ký sẵn sống cfg.resource_url_ttl giây, luôn tải về (attachment) — không mở trong trình duyệt.
"""

import uuid
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models import AdminUser
from app.models_auth import User
from app.models_resources import Resource, ResourceAsset, ResourceDownload
from app.services import storage
from app.services.attachments import FILE_TYPES, _require_storage, safe_filename


def _content_type(filename: str, size: int) -> str:
    ext = filename.rpartition(".")[2].lower() if "." in filename else ""
    if ext not in FILE_TYPES:
        raise HTTPException(400, f"Không hỗ trợ tệp .{ext or '?'} — chỉ nhận {', '.join(sorted(FILE_TYPES))}.")
    max_mb = get_settings().resource_file_max_mb
    if size <= 0:
        raise HTTPException(400, "Tệp rỗng.")
    if size > max_mb * 1024 * 1024:
        raise HTTPException(400, f"Tệp tối đa {max_mb} MB.")
    return FILE_TYPES[ext]


def init_upload(db: Session, r: Resource, admin: AdminUser, filename: str, size: int, title: str = "") -> tuple[ResourceAsset, str]:
    _require_storage()
    name = safe_filename(filename)
    ctype = _content_type(name, size)
    key = f"RESOURCES/{utcnow():%Y-%m}/{uuid.uuid4().hex}/{name}"
    order = db.scalar(select(func.coalesce(func.max(ResourceAsset.sort_order), 0)).where(ResourceAsset.resource_id == r.id)) or 0
    a = ResourceAsset(resource_id=r.id, key=key, filename=name, title=title, content_type=ctype, size=size, sort_order=order + 1,
                      created_by_id=admin.id)
    db.add(a)
    db.commit()
    return a, storage.backend().presign_put(key, ctype)


# chữ ký đầu tệp theo đuôi: tệp đổi đuôi (vd .exe đặt tên .pdf) bị từ chối. csv / txt không có chữ ký → kiểm là chữ UTF-8, không có byte 0.
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # doc / xls / ppt đời cũ
_ZIP = (b"PK\x03\x04", b"PK\x05\x06")  # docx / xlsx / pptx là tệp zip
MAGIC = {"pdf": (b"%PDF-",), "doc": (_OLE,), "xls": (_OLE,), "ppt": (_OLE,), "docx": _ZIP, "xlsx": _ZIP, "pptx": _ZIP, "zip": _ZIP}
SNIFF_BYTES = 4096


def looks_like(ext: str, head: bytes) -> bool:
    """Nội dung thật khớp đuôi tệp đã khai báo không."""
    if ext in MAGIC:
        return head.startswith(MAGIC[ext])
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as e:  # cắt ngang 1 ký tự nhiều byte ở cuối đoạn đọc thì vẫn hợp lệ
        return e.start >= len(head) - 3
    return True


def complete_upload(db: Session, a: ResourceAsset) -> ResourceAsset:
    """Kiểm tệp đã lên R2 đúng như khai báo (dung lượng, loại, chữ ký đầu tệp). Sai → xoá tệp + dòng, báo lỗi."""
    _require_storage()
    if a.status == "ready":
        return a
    st = storage.backend()
    try:
        info = st.head(a.key)
        head = st.get_prefix(a.key, SNIFF_BYTES) if info else b""
    except storage.StorageError:
        raise HTTPException(503, "Kho lưu trữ tạm thời lỗi, vui lòng bấm hoàn tất lại sau.") from None
    if info is None:
        raise HTTPException(400, "Chưa thấy tệp trên kho lưu trữ — vui lòng tải lên lại.")
    too_big = info.size > get_settings().resource_file_max_mb * 1024 * 1024
    wrong_type = bool(info.content_type) and info.content_type.split(";")[0] != a.content_type
    if too_big or wrong_type or not looks_like(a.filename.rpartition(".")[2].lower(), head):
        keys = delete_assets(db, [a])
        db.commit()
        purge(keys)
        raise HTTPException(400, "Tệp tải lên không khớp loại hoặc vượt dung lượng cho phép.")
    a.size, a.status = info.size, "ready"
    db.commit()
    return a


def delete_assets(db: Session, assets: list[ResourceAsset]) -> list[str]:
    """Xoá dòng tệp trong DB (chưa commit) → khoá R2 cần xoá. Gọi purge(keys) SAU khi commit thành công:
    giao dịch lỗi / bị huỷ thì tệp vẫn còn nguyên cho dòng vẫn còn."""
    for a in assets:
        db.delete(a)
    return [a.key for a in assets]


def purge(keys: list[str]) -> None:
    """Xoá tệp trên R2. Lỗi R2 bỏ qua — tệp mồ côi vô hại vì bucket riêng tư."""
    if not keys:
        return
    try:
        storage.backend().delete(keys)
    except storage.StorageError:
        pass


def asset_out(a: ResourceAsset, locked: bool) -> dict:
    ext = a.filename.rpartition(".")[2].upper() if "." in a.filename else ""
    return {"id": a.id, "title": a.title or a.filename, "filename": a.filename, "ext": ext, "size": a.size, "locked": locked}


def download_url(db: Session, r: Resource, a: ResourceAsset, user: User, ip: str) -> str:
    """Gọi sau khi đã kiểm quyền xem (access.Viewer.can_read). Ghi nhật ký tải + kiểm lượt / ngày."""
    cfg = get_settings()
    _require_storage()
    since = utcnow() - timedelta(days=1)
    used = db.scalar(select(func.count()).select_from(ResourceDownload).where(ResourceDownload.user_id == user.id, ResourceDownload.created_at > since))
    if (used or 0) >= cfg.resource_downloads_per_day:
        raise HTTPException(429, f"Bạn đã tải {cfg.resource_downloads_per_day} tệp trong 24 giờ. Vui lòng thử lại sau.")
    db.add(ResourceDownload(resource_id=r.id, asset_id=a.id, user_id=user.id, ip=ip[:64]))
    db.commit()
    return storage.backend().presign_get(a.key, a.filename, False, cfg.resource_url_ttl)


def download_counts(db: Session, resource_id: int) -> dict[int, int]:
    return dict(db.execute(select(ResourceDownload.asset_id, func.count()).where(ResourceDownload.resource_id == resource_id)
                           .group_by(ResourceDownload.asset_id)).all())
