"""Ảnh sự kiện phía khách.

Công khai (/api/events/{slug}/photos):
  GET  ""        thư viện ảnh (ảnh nhỏ + bản xem trước có watermark), lọc theo mục, phân trang
  GET  "/me"     trạng thái của người đang xem: đã đăng nhập chưa, được tìm bằng selfie không (lý do), số dư, ảnh đã mua
                 — không trả 401 để trang công khai không bị chuyển sang trang đăng nhập
Thành viên (/api/member/...):
  POST   /events/{slug}/face-search     tìm ảnh bằng selfie (base64)
  GET    /events/{slug}/face-search     kết quả lần tìm gần nhất (24 giờ)
  DELETE /events/{slug}/face-search     xoá vector selfie đã lưu
  POST   /event-photos/{pid}/download   trừ điểm (lần đầu) → link tải ảnh gốc 60 giây
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import sites
from app.config import get_settings
from app.db import get_db
from app.member_auth import current_member, session_member
from app.models import MemberUser
from app.models_events import Event
from app.models_photos import EventPhoto
from app.security import client_ip
from app.services import event_photos as ph
from app.services import face_client

public = APIRouter(prefix="/api/events")
member = APIRouter(prefix="/api/member")


class SelfieIn(BaseModel):
    image: str = Field(min_length=100, max_length=4_500_000)  # base64 ≤ ~3 MB


def _event(db: Session, slug: str, site: str | None = None) -> Event:
    stmt = select(Event).where(Event.slug == slug, Event.status != "draft", Event.photos_enabled.is_(True))
    if site:
        stmt = stmt.where(Event.site == site)
    e = db.scalar(stmt)
    if not e:
        raise HTTPException(404, "Sự kiện chưa có thư viện ảnh.")
    return e


@public.get("/{slug}/photos")
def gallery(slug: str, request: Request, category: str = "", page: int = Query(1, ge=1, le=10000), db: Session = Depends(get_db)):
    e = _event(db, slug, sites.request_site(request))
    if not ph.storage.configured():
        raise HTTPException(503, "Chưa cấu hình kho lưu trữ ảnh.")
    out = ph.gallery(db, e, category, page)
    out["event"] = {"slug": e.slug, "title": e.title, "starts_at": e.starts_at.isoformat() if e.starts_at else None,
                    "venue": e.venue, "cover_image": e.cover_image, "face_search_until": e.face_search_until.isoformat() if e.face_search_until else None}
    out["face_enabled"] = face_client.configured()
    return out


@public.get("/{slug}/photos/me")
def me(slug: str, request: Request, db: Session = Depends(get_db)):
    e = _event(db, slug, sites.request_site(request))
    m = session_member(request, db)
    reason = ph.search_block_reason(db, e, m)
    out = {
        "logged_in": m is not None,
        "can_search": not reason,
        "reason": reason,
        "price": e.photo_price,
        "balance": None,
        "downloaded": [],
        "has_results": False,
    }
    if m is not None:
        out["balance"] = m.company.points_balance
        out["downloaded"] = sorted(ph.downloaded_ids(db, m.company_id, event_id=e.id))
        out["has_results"] = not reason and ph.last_results(db, e, m) is not None
    return out


@member.post("/events/{slug}/face-search")
def face_search(slug: str, body: SelfieIn, request: Request, m: MemberUser = Depends(current_member), db: Session = Depends(get_db)):
    e = _event(db, slug)
    image = ph.decode_selfie(body.image)
    return ph.search(db, e, m, image, client_ip(request, get_settings()))


@member.get("/events/{slug}/face-search")
def face_search_last(slug: str, m: MemberUser = Depends(current_member), db: Session = Depends(get_db)):
    e = _event(db, slug)
    reason = ph.search_block_reason(db, e, m)
    if reason:
        raise HTTPException(403, reason)
    res = ph.last_results(db, e, m)
    return res if res is not None else {"items": [], "sure": 0, "maybe": 0, "price": e.photo_price, "none": True}


@member.delete("/events/{slug}/face-search")
def face_search_forget(slug: str, m: MemberUser = Depends(current_member), db: Session = Depends(get_db)):
    e = _event(db, slug)
    return {"deleted": ph.forget_search(db, e, m)}


@member.post("/event-photos/{pid}/download")
def download(pid: int, m: MemberUser = Depends(current_member), db: Session = Depends(get_db)):
    p = db.get(EventPhoto, pid)
    e = db.get(Event, p.event_id) if p else None
    if not p or not e or p.status != "done" or not e.photos_enabled or e.status == "draft":
        raise HTTPException(404, "Không tìm thấy ảnh.")
    return ph.download(db, p, e, m)
