"""Trang nội dung sửa được trên trang quản trị — hiện có trang Mô hình (/gioi-thieu/mo-hinh).

Công khai:  GET  /api/pages/{key}                          nội dung đang hiện (chưa sửa lần nào = nội dung mặc định)
Quản trị:   GET  /api/admin/pages/{key}                    nội dung + người sửa cuối + lịch sử các bản trước
            PUT  /api/admin/pages/{key}                    lưu nội dung mới (bản đang hiện được giữ vào lịch sử)
            GET  /api/admin/pages/{key}/default            nội dung mặc định (để khôi phục)
            GET  /api/admin/pages/{key}/revisions/{id}     nội dung một bản cũ (để khôi phục)

Nội dung mặc định: app/content/<key với "-" đổi thành "_">.json. Cấu trúc: app/schemas_pages.py.
"""

import json
import logging
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db
from app.models import AdminUser
from app.models_pages import PAGE_REVISIONS_KEEP, SitePage, SitePageRevision
from app.schemas_pages import PageDoc

log = logging.getLogger("leadscan.pages")

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"
# key → (tên trang trong quản trị, đường dẫn công khai)
PAGES: dict[str, tuple[str, str]] = {
    "mo-hinh": ("Mô hình phễu nội dung", "/gioi-thieu/mo-hinh"),
}

public = APIRouter(prefix="/api/pages")
admin = APIRouter(prefix="/api/admin/pages")


def _iso(dt):
    return dt.isoformat() + "Z" if dt else None


def _key(key: str) -> str:
    if key not in PAGES:
        raise HTTPException(404, "Không có trang này.")
    return key


@lru_cache
def default_content(key: str) -> dict:
    raw = json.loads((CONTENT_DIR / f"{key.replace('-', '_')}.json").read_text(encoding="utf-8"))
    return PageDoc.model_validate(raw).model_dump(mode="json")


def current_content(db: Session, key: str) -> tuple[dict, SitePage | None]:
    row = db.get(SitePage, key)
    if row:
        try:
            return PageDoc.model_validate_json(row.content).model_dump(mode="json"), row
        except ValueError:  # nội dung lưu cũ không còn hợp lệ với cấu trúc mới → hiện mặc định, không làm hỏng trang
            log.exception("Nội dung trang %s không hợp lệ, dùng bản mặc định", key)
    return default_content(key), row


@public.get("/{key}")
def get_public(key: str, db: Session = Depends(get_db)):
    content, _ = current_content(db, _key(key))
    return JSONResponse(content, headers={"Cache-Control": "public, max-age=60"})


def _admin_out(db: Session, key: str) -> dict:
    content, row = current_content(db, key)
    revs = db.scalars(
        select(SitePageRevision).where(SitePageRevision.page_key == key).order_by(SitePageRevision.id.desc()).limit(PAGE_REVISIONS_KEEP)
    ).unique().all()
    name, path = PAGES[key]
    return {
        "key": key,
        "name": name,
        "path": path,
        "content": content,
        "is_default": row is None,
        "updated_at": _iso(row.updated_at) if row else None,
        "updated_by": row.updated_by.full_name if row and row.updated_by else None,
        "revisions": [
            {"id": r.id, "note": r.note, "actor": r.actor.full_name if r.actor else None, "created_at": _iso(r.created_at)} for r in revs
        ],
    }


@admin.get("/{key}")
def admin_get(key: str, _: AdminUser = Depends(require_perm("pages.view")), db: Session = Depends(get_db)):
    return _admin_out(db, _key(key))


@admin.get("/{key}/default")
def admin_default(key: str, _: AdminUser = Depends(require_perm("pages.view"))):
    return default_content(_key(key))


@admin.get("/{key}/revisions/{rev_id}")
def admin_revision(key: str, rev_id: int, _: AdminUser = Depends(require_perm("pages.view")), db: Session = Depends(get_db)):
    r = db.get(SitePageRevision, rev_id)
    if not r or r.page_key != _key(key):
        raise HTTPException(404, "Không tìm thấy bản lưu này.")
    try:
        return PageDoc.model_validate_json(r.content).model_dump(mode="json")
    except ValueError:
        raise HTTPException(409, "Bản lưu này không còn khớp cấu trúc trang hiện tại.")


class SaveIn(BaseModel):
    content: PageDoc
    note: str = Field("", max_length=200)


@admin.put("/{key}")
def admin_save(key: str, body: SaveIn, user: AdminUser = Depends(require_perm("pages.edit")), db: Session = Depends(get_db)):
    key = _key(key)
    old, row = current_content(db, key)
    new = body.content.model_dump(mode="json")
    if new == old:
        return _admin_out(db, key)
    db.add(SitePageRevision(page_key=key, content=json.dumps(old, ensure_ascii=False), note=body.note.strip(), actor_id=user.id))
    text = json.dumps(new, ensure_ascii=False)
    if row:
        row.content, row.updated_by_id = text, user.id
    else:
        db.add(SitePage(key=key, content=text, updated_by_id=user.id))
    db.flush()
    keep = select(SitePageRevision.id).where(SitePageRevision.page_key == key).order_by(SitePageRevision.id.desc()).limit(PAGE_REVISIONS_KEEP)
    db.execute(delete(SitePageRevision).where(SitePageRevision.page_key == key, SitePageRevision.id.not_in(keep.scalar_subquery())))
    db.commit()
    log.info("Trang %s được sửa bởi %s", key, user.email)
    return _admin_out(db, key)
