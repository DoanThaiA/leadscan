"""Thư viện tài nguyên — AI soạn playbook (M3). Nghiệp vụ ở app/resources/sources.py và app/resources/ai_playbook.py.

  /api/admin/resources/{rid}/sources/*      chữ nguồn: phụ đề .srt/.vtt, chữ dán tay, chữ từ PDF slide đã tải lên
  /api/admin/resources/{rid}/generate       AI soạn (chạy nền) → bản nháp chờ duyệt
  /api/admin/resources/{rid}/playbooks/*    các lần AI soạn của 1 tài liệu, bỏ bản nháp
  /api/admin/resource-playbooks             hàng chờ duyệt (mọi tài liệu)

Dùng bản nháp: trang soạn nạp vào form → người duyệt sửa → Lưu kèm playbook_id (routes/resources.py) → bản "Đã dùng".
Đăng tài liệu vẫn cần quyền resources.publish như mọi lần — AI không bao giờ tự đăng.
"""

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import ai
from app.auth import require_perm
from app.db import get_db, utcnow
from app.models import AdminUser
from app.models_resources import PLAYBOOK_STATUSES, SOURCE_KINDS, Resource, ResourceAsset, ResourcePlaybook, ResourceSource
from app.resources import chunks, sources
from app.resources.catalog import iso
from app.services import storage
from app.services.storage import StorageError

admin = APIRouter(prefix="/api/admin/resources")
queue = APIRouter(prefix="/api/admin/resource-playbooks")

MAX_TEXT_CHARS = 2_000_000  # tệp phụ đề / chữ dán gửi lên (trước khi gộp & cắt)
MAX_PDF_MB = 50
STUCK_AFTER = timedelta(minutes=15)  # bản "Đang soạn" quá lâu (worker chết giữa chừng) → coi là lỗi


def _resource(db: Session, rid: int) -> Resource:
    r = db.get(Resource, rid)
    if not r:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    if r.article_id:
        raise HTTPException(409, "Tài liệu trỏ sang bài viết — nội dung soạn ở trang bài viết.")
    return r


def source_out(s: ResourceSource, full: bool = False) -> dict:
    out = {"kind": s.kind, "label": SOURCE_KINDS[s.kind], "filename": s.filename, "chars": s.chars, "redactions": s.redactions,
           "segments_count": len(s.segments), "created_at": iso(s.created_at)}
    return {**out, "segments": s.segments} if full else out


def playbook_out(p: ResourcePlaybook, full: bool = False) -> dict:
    out = {
        "id": p.id, "resource": {"id": p.resource.id, "title": p.resource.title}, "status": p.status, "status_label": PLAYBOOK_STATUSES[p.status],
        "error": p.error, "flags": p.flags or [], "provider": p.provider, "model": p.model, "input_tokens": p.input_tokens,
        "output_tokens": p.output_tokens, "cost_usd": round(p.cost_usd, 4), "requested_by": p.requested_by.full_name if p.requested_by else "",
        "created_at": iso(p.created_at), "finished_at": iso(p.finished_at), "reviewed_at": iso(p.reviewed_at),
    }
    return {**out, "data": p.data} if full else out


def _save_source(db: Session, r: Resource, kind: str, filename: str, segments: list[dict], user: AdminUser, background: BackgroundTasks) -> ResourceSource:
    segs, chars, hidden = sources.clean(segments)
    s = db.scalar(select(ResourceSource).where(ResourceSource.resource_id == r.id, ResourceSource.kind == kind)) or ResourceSource(resource_id=r.id, kind=kind)
    s.filename, s.segments, s.chars, s.redactions, s.created_by_id, s.created_at = filename[:200], segs, chars, hidden, user.id, utcnow()
    db.add(s)
    chunks.refresh(db, r)
    chunks.mark_stale(db, [r.id])  # vector dựng lại ở worker
    db.commit()
    chunks.index_later(r.id, background)  # phụ đề / slide cũng tìm được (đoạn trích kèm mốc phút)
    return s


# ------------------------------------------------------------------ chữ nguồn


@admin.get("/{rid}/sources")
def list_sources(rid: int, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResourceSource).where(ResourceSource.resource_id == rid).order_by(ResourceSource.id)).all()
    return {"items": [source_out(s) for s in rows], "ai_ready": ai.configured(), "ai_model": ai.describe()}


@admin.get("/{rid}/sources/{kind}")
def get_source(rid: int, kind: str, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    s = db.scalar(select(ResourceSource).where(ResourceSource.resource_id == rid, ResourceSource.kind == kind))
    if not s:
        raise HTTPException(404, "Chưa có nguồn này.")
    return source_out(s, full=True)


class TextSourceIn(BaseModel):
    filename: str = Field("", max_length=200)
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


@admin.put("/{rid}/sources/{kind}")
def put_text_source(
    rid: int, kind: str, body: TextSourceIn, background: BackgroundTasks, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db),
):
    """Phụ đề (.srt / .vtt — trang soạn đọc tệp rồi gửi chữ) hoặc chữ dán tay. Gửi lại = thay bản cũ."""
    parse = {"captions": sources.parse_captions, "text": sources.parse_text}.get(kind)
    if not parse:
        raise HTTPException(404, "Loại nguồn không hợp lệ.")
    return source_out(_save_source(db, _resource(db, rid), kind, body.filename, parse(body.text), user, background))


class SlidesSourceIn(BaseModel):
    asset_id: int


@admin.post("/{rid}/sources/slides")
def slides_source(
    rid: int, body: SlidesSourceIn, background: BackgroundTasks, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db),
):
    """Bóc chữ từng trang của 1 tệp PDF đã tải lên ở mục Tệp tải về."""
    r = _resource(db, rid)
    a = db.get(ResourceAsset, body.asset_id)
    if not a or a.resource_id != r.id or a.status != "ready":
        raise HTTPException(404, "Không tìm thấy tệp.")
    if a.content_type != "application/pdf":
        raise HTTPException(422, "Chỉ bóc chữ được từ tệp PDF. PowerPoint: xuất ra PDF rồi tải lên.")
    if a.size > MAX_PDF_MB * 1024 * 1024:
        raise HTTPException(422, f"PDF quá lớn để bóc chữ (tối đa {MAX_PDF_MB} MB).")
    try:
        data = storage.backend().get_bytes(a.key)
    except StorageError as e:
        raise HTTPException(503, "Kho lưu trữ tạm thời không đọc được tệp, thử lại sau.") from e
    return source_out(_save_source(db, r, "slides", a.filename, sources.parse_pdf(data), user, background))


@admin.delete("/{rid}/sources/{kind}", status_code=204)
def delete_source(rid: int, kind: str, background: BackgroundTasks, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    s = db.scalar(select(ResourceSource).where(ResourceSource.resource_id == rid, ResourceSource.kind == kind))
    if s:
        db.delete(s)
        db.flush()
        chunks.refresh(db, db.get(Resource, rid))
        chunks.mark_stale(db, [rid])
        db.commit()
        chunks.index_later(rid, background)
    return Response(status_code=204)


# ------------------------------------------------------------------ AI soạn


@admin.post("/{rid}/generate", status_code=202)
def generate(rid: int, background: BackgroundTasks, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    from app.worker import enqueue, resource_generate_task, run_resource_playbook

    r = _resource(db, rid)
    if not ai.configured():
        raise HTTPException(409, "Chưa cấu hình khoá AI (COHERE_API_KEY hoặc DEEPSEEK_API_KEY).")
    if not db.scalar(select(func.count()).select_from(ResourceSource).where(ResourceSource.resource_id == r.id)):
        raise HTTPException(409, "Chưa có chữ nguồn — tải phụ đề, bóc chữ slide hoặc dán chữ trước.")
    busy = db.scalars(select(ResourcePlaybook).where(ResourcePlaybook.resource_id == r.id, ResourcePlaybook.status.in_(("queued", "running")))).all()
    for p in busy:
        if p.created_at < utcnow() - STUCK_AFTER:
            p.status, p.error, p.finished_at = "failed", "Quá thời gian, không nhận được kết quả.", utcnow()
        else:
            raise HTTPException(409, "AI đang soạn tài liệu này, chờ xong rồi thử lại.")
    p = ResourcePlaybook(resource_id=r.id, requested_by_id=user.id, flags=[])
    db.add(p)
    db.commit()
    if not enqueue(resource_generate_task, p.id):
        background.add_task(run_resource_playbook, p.id)  # không có Redis (máy dev) → chạy sau khi trả lời
    db.refresh(p)
    return playbook_out(p)


@admin.get("/{rid}/playbooks")
def list_playbooks(rid: int, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResourcePlaybook).where(ResourcePlaybook.resource_id == rid).order_by(ResourcePlaybook.id.desc()).limit(20)).all()
    return {"items": [playbook_out(p) for p in rows]}


def _playbook(db: Session, rid: int, pid: int) -> ResourcePlaybook:
    p = db.get(ResourcePlaybook, pid)
    if not p or p.resource_id != rid:
        raise HTTPException(404, "Không tìm thấy bản AI soạn.")
    return p


@admin.get("/{rid}/playbooks/{pid}")
def get_playbook(rid: int, pid: int, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    return playbook_out(_playbook(db, rid, pid), full=True)


@admin.post("/{rid}/playbooks/{pid}/reject")
def reject_playbook(rid: int, pid: int, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    p = _playbook(db, rid, pid)
    if p.status != "draft":
        raise HTTPException(409, "Chỉ bỏ được bản đang chờ duyệt.")
    p.status, p.reviewed_by_id, p.reviewed_at = "rejected", user.id, utcnow()
    db.commit()
    return playbook_out(p)


def mark_used(db: Session, r: Resource, pid: int, user: AdminUser) -> None:
    """Gọi khi lưu tài liệu kèm playbook_id: bản nháp đã được người duyệt nạp vào form, sửa và lưu."""
    p = db.get(ResourcePlaybook, pid)
    if not p or p.resource_id != r.id:
        raise HTTPException(404, "Không tìm thấy bản AI soạn.")
    if p.status == "draft":
        p.status, p.reviewed_by_id, p.reviewed_at = "approved", user.id, utcnow()


# ------------------------------------------------------------------ hàng chờ duyệt


@queue.get("")
def review_queue(status: str = Query("draft", max_length=12), _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    stmt = select(ResourcePlaybook)
    if status:
        stmt = stmt.where(ResourcePlaybook.status == status)
    rows = db.scalars(stmt.order_by(ResourcePlaybook.id.desc()).limit(200)).all()
    counts = dict(db.execute(select(ResourcePlaybook.status, func.count()).group_by(ResourcePlaybook.status)).all())
    return {"items": [playbook_out(p) for p in rows], "counts": counts, "statuses": PLAYBOOK_STATUSES}
