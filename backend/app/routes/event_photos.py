"""Ảnh sự kiện phía khách — công khai, không cần đăng nhập, miễn phí.

/api/events/{slug}/photos:
  GET  ""                  thư viện ảnh (ảnh nhỏ + bản xem trước có watermark), lọc theo mục, phân trang
  POST "/search"           tìm ảnh bằng selfie (base64) → danh sách ảnh có khuôn mặt khớp
  POST "/{pid}/download"   link tải ảnh gốc 60 giây

Sự kiện trang nào xem ảnh ở trang đó (header x-leadscan-site: leadscan.net / c89 / epc). Sự kiện cùng tên + cùng ngày
ở nhiều trang dùng chung 1 bộ ảnh (services/event_photo_groups.py): mỗi trang hiện bộ ảnh chung qua slug của chính nó.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import sites
from app.config import get_settings
from app.db import get_db
from app.member_auth import session_member
from app.models_events import Event
from app.models_photos import EventPhoto
from app.security import client_ip
from app.services import event_photo_groups as grp
from app.services import event_photos as ph
from app.services import face_client

public = APIRouter(prefix="/api/events")


class SelfieIn(BaseModel):
    image: str = Field(min_length=100, max_length=4_500_000)  # base64 ≤ ~3 MB


def _event(db: Session, slug: str, site: str) -> Event:
    e = db.scalar(select(Event).where(Event.slug == slug, Event.site == site, Event.status != "draft", Event.photos_enabled.is_(True)))
    if not e:
        raise HTTPException(404, "Sự kiện chưa có thư viện ảnh.")
    return e


def _photos(db: Session, slug: str, request: Request) -> tuple[Event, Event]:
    """(sự kiện của trang đang xem, sự kiện giữ bộ ảnh của nhóm)."""
    e = _event(db, slug, sites.request_site(request))
    return e, grp.owner(db, e)


@public.get("/{slug}/photos")
def gallery(slug: str, request: Request, category: str = "", page: int = Query(1, ge=1, le=10000), db: Session = Depends(get_db)):
    e, o = _photos(db, slug, request)
    if not ph.storage.configured():
        raise HTTPException(503, "Chưa cấu hình kho lưu trữ ảnh.")
    out = ph.gallery(db, o, category, page)
    out["event"] = {"slug": e.slug, "title": e.title, "starts_at": e.starts_at.isoformat() if e.starts_at else None,
                    "venue": e.venue, "cover_image": e.cover_image, "face_search_until": e.face_search_until.isoformat() if e.face_search_until else None}
    out["face_enabled"] = face_client.configured()
    out["search_block"] = ph.search_block_reason(o)  # "" = tìm được
    return out


@public.post("/{slug}/photos/search")
def face_search(slug: str, body: SelfieIn, request: Request, db: Session = Depends(get_db)):
    _, o = _photos(db, slug, request)
    image = ph.decode_selfie(body.image)
    m = session_member(request, db)  # đăng nhập hay không đều được; có thì ghi vào nhật ký
    return ph.search(db, o, image, client_ip(request, get_settings()), m.id if m else None)


@public.post("/{slug}/photos/{pid}/download")
def download(slug: str, pid: int, request: Request, db: Session = Depends(get_db)):
    _, o = _photos(db, slug, request)
    p = db.get(EventPhoto, pid)
    if not p or p.event_id != o.id or p.status != "done":
        raise HTTPException(404, "Không tìm thấy ảnh.")
    return ph.download(db, p, client_ip(request, get_settings()))
