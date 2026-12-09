"""Đo phễu thư viện tài nguyên & công cụ (app/resources/analytics.py).

  POST /api/resource-events        trình duyệt gửi sự kiện (xem, phát video, bấm mở khoá, bấm CTA, dùng công cụ) — 204, không lỗi ra giao diện
  GET  /api/admin/resource-stats   trang quản trị Thống kê: phễu theo tài liệu, công cụ, nguồn truy cập, câu hỏi AI chưa trả lời được
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounts
from app.auth import require_perm
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import AdminUser
from app.models_resources import EVENT_KINDS, Resource
from app.resources import analytics
from app.resources.tool_catalog import TOOLS
from app.security import add_hit, client_ip, origin_allowed, rate_limited, sha256

public = APIRouter(prefix="/api/resource-events")
admin = APIRouter(prefix="/api/admin/resource-stats")

PER_IP_HOUR = 240
CLIENT_KINDS = set(EVENT_KINDS) - {"tool_export"}  # tải Excel ghi ở máy chủ khi tạo tệp thành công


class EventIn(BaseModel):
    kind: str = Field(max_length=20)
    slug: str = Field("", max_length=160)  # tài liệu
    tool: str = Field("", max_length=60)  # công cụ
    anon_id: str = Field(pattern=r"^[A-Za-z0-9-]{8,40}$")
    source: str = Field("", max_length=200)


@public.post("", status_code=204)
def track(body: EventIn, request: Request, db: Session = Depends(get_db)):
    """Sai dữ liệu / quá nhiều → vẫn 204 (beacon không cần biết), chỉ không ghi."""
    cfg = get_settings()
    key = f"track:{sha256(client_ip(request, cfg))[:32]}"
    if body.kind not in CLIENT_KINDS or not origin_allowed(request, cfg) or rate_limited(db, key, PER_IP_HOUR, timedelta(hours=1)):
        return Response(status_code=204)
    rid = None
    if body.slug:
        rid = db.scalar(select(Resource.id).where(Resource.slug == body.slug, Resource.status == "published", Resource.published_at <= utcnow()))
        if rid is None:
            return Response(status_code=204)
    if body.tool and body.tool not in TOOLS:
        return Response(status_code=204)
    if rid is None and not body.tool:
        return Response(status_code=204)
    user = accounts.session_user(request, db)
    if analytics.record(db, body.kind, resource_id=rid, tool=body.tool, user_id=user.id if user else None, anon_id=body.anon_id, source=body.source.lower()):
        add_hit(db, key)
        db.commit()
    return Response(status_code=204)


@admin.get("")
def stats(days: int = Query(30, ge=1, le=analytics.KEEP_DAYS), _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    return {**analytics.report(db, days), "tool_names": TOOLS}
