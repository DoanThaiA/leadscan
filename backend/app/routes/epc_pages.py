"""CMS của website EPC: mọi trang công khai (kể cả trang chủ) là 1 EpcPage sửa được ở epc.leadscan.net/admin/noi-dung.

Nội dung mặc định: app/content/epc_pages.json. Trang đã sửa / trang thêm mới lưu ở site_pages, key = "epc:<đường dẫn>";
bản trước mỗi lần lưu nằm ở site_page_revisions.

Công khai:  GET /api/epc/pages            danh sách trang đang hiện (menu, sitemap)
            GET /api/epc/page?path=/x     nội dung 1 trang; đang ẩn = 404
Quản trị:   /api/admin/epc/pages…         danh sách, xem, lưu, xoá (trang có sẵn = về mặc định), lịch sử
"""

import json
import logging
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db
from app.models import AdminUser
from app.models_pages import PAGE_REVISIONS_KEEP, SitePage, SitePageRevision
from app.routes.epc import _iso
from app.schemas_epc import EpcPage, PageSaveIn
from app.schemas_jobs import CoverInitIn
from app.services import job_covers

log = logging.getLogger("leadscan.epc")
FILE = Path(__file__).resolve().parent.parent / "content" / "epc_pages.json"
PREFIX = "epc:"

public = APIRouter(prefix="/api/epc")
admin = APIRouter(prefix="/api/admin/epc/pages")


@lru_cache
def defaults() -> dict[str, EpcPage]:
    return {p.path: p for p in map(EpcPage.model_validate, json.loads(FILE.read_text(encoding="utf-8")))}


def _parse(row: SitePage) -> EpcPage | None:
    try:
        return EpcPage.model_validate_json(row.content)
    except ValueError:  # cấu trúc cũ không còn hợp lệ → dùng bản mặc định, không làm hỏng website
        log.exception("Nội dung trang %s không hợp lệ", row.key)
        return None


def all_pages(db: Session) -> list[tuple[EpcPage, SitePage | None]]:
    rows = {r.key[len(PREFIX):]: r for r in db.scalars(select(SitePage).where(SitePage.key.startswith(PREFIX))).unique()}
    out = []
    for path, page in defaults().items():
        row = rows.pop(path, None)
        out.append(((row and _parse(row)) or page, row))
    return out + [(p, r) for r in rows.values() if (p := _parse(r))]


def get_page(db: Session, path: str) -> tuple[EpcPage | None, SitePage | None]:
    row = db.get(SitePage, PREFIX + path)
    return (row and _parse(row)) or defaults().get(path), row


@public.get("/pages")
def public_pages(db: Session = Depends(get_db)):
    return {"items": [{"path": p.path, "title": p.title, "updated_at": _iso(r.updated_at) if r else None} for p, r in all_pages(db) if p.visible]}


@public.get("/page")
def public_page(path: str = Query(max_length=60), db: Session = Depends(get_db)):
    page, _ = get_page(db, path)
    if not page or not page.visible:
        raise HTTPException(404, "Không có trang này.")
    return page.model_dump(mode="json")


@admin.get("")
def admin_pages(_: AdminUser = Depends(require_perm("epc_site.view")), db: Session = Depends(get_db)):
    return {"items": [
        {"path": p.path, "title": p.title, "visible": p.visible, "builtin": p.path in defaults(), "edited": r is not None,
         "updated_at": _iso(r.updated_at) if r else None, "updated_by": r.updated_by.full_name if r and r.updated_by else None}
        for p, r in all_pages(db)]}


@admin.post("/images/init", status_code=201)
def image_init(body: CoverInitIn, _: AdminUser = Depends(require_perm("epc_site.edit"))):
    """Ảnh trong trang: cấp link PUT ký sẵn (chung kho ảnh bìa với sự kiện)."""
    return job_covers.init_upload(body.filename, body.size)


@admin.post("/images/{upload_id}/complete")
def image_complete(upload_id: str, _: AdminUser = Depends(require_perm("epc_site.edit"))):
    return job_covers.complete_upload(upload_id)


@admin.get("/one")
def admin_page(path: str = Query(max_length=60), _: AdminUser = Depends(require_perm("epc_site.view")), db: Session = Depends(get_db)):
    page, row = get_page(db, path)
    if not page:
        raise HTTPException(404, "Không có trang này.")
    revs = db.scalars(select(SitePageRevision).where(SitePageRevision.page_key == PREFIX + path).order_by(SitePageRevision.id.desc())).unique().all()
    return {
        "content": page.model_dump(mode="json"), "builtin": path in defaults(), "edited": row is not None,
        "revisions": [{"id": r.id, "actor": r.actor.full_name if r.actor else None, "created_at": _iso(r.created_at)} for r in revs],
    }


@admin.get("/revisions/{rev_id}")
def admin_revision(rev_id: int, _: AdminUser = Depends(require_perm("epc_site.view")), db: Session = Depends(get_db)):
    r = db.get(SitePageRevision, rev_id)
    if not r or not r.page_key.startswith(PREFIX):
        raise HTTPException(404, "Không tìm thấy bản lưu này.")
    try:
        return EpcPage.model_validate_json(r.content).model_dump(mode="json")
    except ValueError:
        raise HTTPException(409, "Bản lưu này không còn khớp cấu trúc trang hiện tại.") from None


def _keep(db: Session, page: EpcPage, user: AdminUser) -> None:
    """Giữ bản đang hiện vào lịch sử, xoá bớt bản quá cũ."""
    key = PREFIX + page.path
    db.add(SitePageRevision(page_key=key, content=page.model_dump_json(), actor_id=user.id))
    db.flush()
    keep = db.scalars(select(SitePageRevision.id).where(SitePageRevision.page_key == key).order_by(SitePageRevision.id.desc()).limit(PAGE_REVISIONS_KEEP)).all()
    db.execute(delete(SitePageRevision).where(SitePageRevision.page_key == key, SitePageRevision.id.not_in(keep)))


@admin.put("")
def admin_save(body: PageSaveIn, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    new = body.content
    old, row = get_page(db, new.path)
    if body.create and old:
        raise HTTPException(409, "Đường dẫn này đã có trang.")
    if not body.create and not old:
        raise HTTPException(404, "Không có trang này.")
    if new.path == "/" and not new.visible:
        raise HTTPException(422, "Không ẩn được trang chủ.")
    if old != new:
        if old:
            _keep(db, old, user)
        row = row or SitePage(key=PREFIX + new.path)
        row.content, row.updated_by_id = new.model_dump_json(), user.id
        db.add(row)
        db.commit()
    return admin_page(new.path, user, db)


@admin.delete("", status_code=204)
def admin_delete(path: str = Query(max_length=60), user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    """Trang tự thêm: xoá. Trang có sẵn: bỏ bản đã sửa, về nội dung mặc định. Bản vừa bỏ vẫn còn trong lịch sử."""
    page, row = get_page(db, path)
    if not row:
        raise HTTPException(404, "Trang này chưa có bản sửa nào.")
    if page:
        _keep(db, page, user)
    db.delete(row)
    db.commit()
