"""API quản trị ảnh sự kiện: cài đặt thư viện ảnh, tải ảnh lên (trình duyệt PUT thẳng R2), nhận diện lại, xoá.

Phạm vi theo trang giống admin_events (cổng c89 / epc chỉ thấy sự kiện của mình). Sự kiện dùng chung ảnh với sự kiện
cùng tên + cùng ngày ở trang khác (services/event_photo_groups.py) → mọi thao tác ảnh làm trên bộ ảnh chung của nhóm.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db
from app.models import AdminUser
from app.models_photos import FACE_STATUSES, PHOTO_STATUSES, EventPhoto
from app.routes.admin_events import _get_event, _scope
from app.services import event_photo_groups as grp
from app.services import event_photo_sources as src
from app.services import event_photos as ph
from app.services import gdrive

router = APIRouter(prefix="/api/admin/events/{eid}/photos")

MAX_BATCH = 100


class PhotoSettingsIn(BaseModel):
    photos_enabled: bool
    face_search_until: date | None = None
    photo_categories: list[str] = Field(default_factory=list, max_length=ph.MAX_CATEGORIES)

    @field_validator("photo_categories")
    @classmethod
    def _cats(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for c in v:
            c = ph.clean_category(c)
            if c and c not in out:
                out.append(c)
        return out


class FileIn(BaseModel):
    filename: str = Field(max_length=255)
    size: int = Field(ge=0)
    sha256: str = Field(max_length=64)


class InitIn(BaseModel):
    category: str = Field("", max_length=200)
    create_category: bool = False  # tải thư mục, chia mục theo thư mục con → mục chưa có thì tạo
    files: list[FileIn] = Field(min_length=1, max_length=MAX_BATCH)


class IdsIn(BaseModel):
    ids: list[int] = Field(default_factory=list, max_length=2000)
    failed_only: bool = False


class DriveCheckIn(BaseModel):
    url: str = Field(min_length=10, max_length=500)


class DriveImportIn(DriveCheckIn):
    category: str = Field("", max_length=60)  # mục cho ảnh ở thư mục gốc (và mọi ảnh nếu không chia theo thư mục con)
    split_subfolders: bool = False


class PhotoPatch(BaseModel):
    category: str = Field(max_length=60)


def _photos_of(db: Session, eid: int, request: Request, user: AdminUser):
    """Sự kiện admin đang mở (kiểm tra phạm vi trang) → sự kiện giữ bộ ảnh của nhóm."""
    return grp.owner(db, _get_event(db, eid, _scope(request, user)))


def _settings(e) -> dict:
    return {
        "photos_enabled": e.photos_enabled,
        "face_search_until": e.face_search_until.isoformat() if e.face_search_until else None,
        "photo_categories": e.photo_categories or [],
    }


@router.get("")
def list_photos(
    eid: int,
    request: Request,
    status: str = "",
    category: str | None = None,
    page: int = Query(1, ge=1),
    user: AdminUser = Depends(require_perm("events.view")),
    db: Session = Depends(get_db),
):
    cur = _get_event(db, eid, _scope(request, user))
    e = grp.link(db, cur)  # vừa có sự kiện cùng tên + cùng ngày ở trang khác → gộp ngay, không chờ lượt dọn 30 phút
    per = 60
    stmt = select(EventPhoto).where(EventPhoto.event_id == e.id)
    if status == "face_failed":  # đã lên thư viện nhưng nhận diện lỗi
        stmt = stmt.where(EventPhoto.status == "done", EventPhoto.face_status == "failed")
    elif status in PHOTO_STATUSES:
        stmt = stmt.where(EventPhoto.status == status)
    if category is not None:
        stmt = stmt.where(EventPhoto.category == category)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(EventPhoto.id.desc()).offset((page - 1) * per).limit(per)).all()
    items = []
    for p in rows:
        d = ph.item(p) if p.thumb_key else {"id": p.id, "category": p.category, "width": p.width, "height": p.height, "thumb": "", "preview": ""}
        d.update(filename=p.filename, status=p.status, error=p.error, face_count=p.face_count, size=p.size,
                 face_status=p.face_status, face_error=p.face_error, downloads=p.downloads)
        items.append(d)
    return {
        "event": {"id": cur.id, "title": cur.title, "slug": cur.slug, "site": cur.site, "status": cur.status,
                  "photo_shared": cur.photo_shared},
        "group": grp.info(db, cur),  # [] = không dùng chung ảnh với trang nào
        "settings": _settings(e),
        "stats": ph.admin_stats(db, e),
        "statuses": PHOTO_STATUSES,
        "face_statuses": FACE_STATUSES,
        "sources": src.list_sources(db, e),
        "gdrive_ready": gdrive.configured(),
        "gdrive_account": gdrive.account_email(),
        "items": items,
        "total": total,
        "page": page,
        "pages": max(1, -(-total // per)),
    }


@router.put("/settings")
def save_settings(eid: int, body: PhotoSettingsIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    e.photos_enabled = body.photos_enabled
    e.face_search_until = body.face_search_until
    e.photo_categories = body.photo_categories
    grp.sync_settings(db, e)  # cả nhóm dùng chung ảnh cùng cài đặt
    db.commit()
    # tắt thư viện / hết hạn → xoá vector khuôn mặt ngay; mở lại → nhận diện các ảnh chưa có vector
    queued = ph.sync_faces(db, e)
    return {**_settings(e), "queued": queued}


@router.post("/unlink")
def unlink(eid: int, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    """Tách riêng: sự kiện này có thư viện ảnh riêng (rỗng), ảnh đã có ở lại với các trang kia."""
    grp.unlink(db, _get_event(db, eid, _scope(request, user)))
    return {"ok": True}


@router.post("/share")
def share(eid: int, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    """Dùng chung lại với sự kiện cùng tên + cùng ngày ở trang khác (gộp ngay nếu có)."""
    e = _get_event(db, eid, _scope(request, user))
    grp.share(db, e)
    return {"ok": True, "group": grp.info(db, e)}


@router.post("/init")
def init_upload(eid: int, body: InitIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    files = ph.init_batch(db, e, [f.model_dump() for f in body.files], body.category, user.id, body.create_category)
    return {"files": files, "categories": e.photo_categories or []}


@router.post("/complete")
def complete_upload(eid: int, body: IdsIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    return ph.complete(db, e, body.ids)


@router.post("/reindex")
def reindex(eid: int, body: IdsIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    return {"queued": ph.reindex(db, e, body.ids or None, body.failed_only)}


@router.post("/delete")
def delete_many(eid: int, body: IdsIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    if not body.ids:
        raise HTTPException(400, "Chưa chọn ảnh nào.")
    return {"deleted": ph.delete_photos(db, e, body.ids)}


@router.post("/drive/check")
def drive_check(eid: int, body: DriveCheckIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    """Xem trước thư mục Drive: tên, số ảnh, ảnh mới / đã có, thư mục con — chưa lấy ảnh nào."""
    e = _photos_of(db, eid, request, user)
    return src.check(db, e, body.url)


@router.post("/drive/import")
def drive_import(eid: int, body: DriveImportIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    s = src.start(db, e, body.url, body.category, body.split_subfolders, user.id)
    db.refresh(s)
    return src.item(s)


@router.post("/drive/{sid}/sync")
def drive_sync(eid: int, sid: int, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    s = src.resync(db, e, sid)
    db.refresh(s)
    return src.item(s)


@router.delete("/drive/{sid}")
def drive_remove(eid: int, sid: int, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    src.remove(db, e, sid)
    return {"ok": True}


@router.patch("/{pid}")
def update_photo(eid: int, pid: int, body: PhotoPatch, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = _photos_of(db, eid, request, user)
    p = db.get(EventPhoto, pid)
    if not p or p.event_id != e.id:
        raise HTTPException(404, "Không tìm thấy ảnh.")
    if body.category and body.category not in (e.photo_categories or []):
        raise HTTPException(400, "Mục ảnh không có trong danh sách mục của sự kiện.")
    p.category = body.category
    db.commit()
    return {"id": p.id, "category": p.category}
