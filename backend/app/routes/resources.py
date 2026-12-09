"""Thư viện tài nguyên tri thức (/tai-nguyen) — API. Nghiệp vụ nằm ở app/resources/.

  /api/resources/*                công khai: danh sách + bộ lọc, chủ đề, thẻ, diễn giả, chi tiết (cắt theo quyền),
                                  tải tệp (cần đăng nhập), mở khoá bằng điểm (cần thành viên còn hạn)
  /api/member/resources/*         tài liệu doanh nghiệp đã mở khoá
  /api/admin/resources/*          soạn tài liệu, tệp, ảnh bìa, lịch sử bản, gắn bài viết có sẵn
  /api/admin/resource-tags/*      thẻ: kỹ năng / ngành / chương trình
  /api/admin/resource-people/*    diễn giả / tác giả
  /api/admin/resource-unlocks/*   lượt mở khoá, hoàn điểm
AI soạn playbook (chữ nguồn, bản nháp, hàng chờ duyệt): routes/resource_ai.py
"""

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ai, permissions
from app.auth import require_perm
from app.config import get_settings
from app.db import get_db, utcnow
from app.member_auth import current_member
from app.models import AdminUser, Article, MemberUser
from app.models_resources import (
    PERSON_ROLES, RESOURCE_ACCESS, RESOURCE_KINDS, RESOURCE_STATUSES, REVENUE_BANDS, TAG_KINDS, Resource, ResourceAsset,
    ResourceDownload, ResourcePerson, ResourcePersonLink, ResourceRevision, ResourceTag, ResourceUnlock, resource_tag_links,
)
from app.resources import ask, catalog, chunks, files, recommend
from app.resources import unlock as unlocks
from app.resources.access import Viewer, cut_content, viewer
from app.resources.catalog import card_out, iso, person_out, tag_out
from app.resources.content import PersonIn, ResourceIn, TagIn, fold
from app.resources.quota import quota
from app.routes import resource_ai
from app.routes.public_opportunities import public_out
from app.schemas import Line
from app.schemas_jobs import CoverInitIn, slugify
from app.security import client_ip, origin_allowed
from app.services import job_covers
from app.services.catalog import membership_active
from app.services.storage import StorageError

public = APIRouter(prefix="/api/resources")
member = APIRouter(prefix="/api/member/resources")
admin = APIRouter(prefix="/api/admin/resources")
tags_admin = APIRouter(prefix="/api/admin/resource-tags")
people_admin = APIRouter(prefix="/api/admin/resource-people")
unlocks_admin = APIRouter(prefix="/api/admin/resource-unlocks")

COVER_PREFIX = "resource-covers"
COVER_PATH = "/api/resources/covers"


# ================================================================== công khai


@public.get("")
def list_resources(
    q: str = Query("", max_length=100), skill: str = Query("", max_length=80), industry: str = Query("", max_length=80),
    series: str = Query("", max_length=80), kind: str = Query("", max_length=16), band: str = Query("", max_length=20),
    access: str = Query("", max_length=10), sort: str = Query("featured", pattern="^(featured|new)$"),
    page: int = Query(1, ge=1, le=500), page_size: int = Query(24, ge=1, le=60), db: Session = Depends(get_db),
):
    return catalog.list_public(db, q=q, skill=skill, industry=industry, series=series, kind=kind, band=band, access=access,
                               sort=sort, page=page, page_size=page_size)


@public.get("/index")
def index(db: Session = Depends(get_db)):
    """Mục lục + sitemap: mọi tài liệu đang đăng trong 1 lần gọi."""
    return {"items": catalog.index_public(db)}


@public.get("/topics")
def topics(db: Session = Depends(get_db)):
    return {"items": catalog.topics(db)}


@public.get("/tags")
def tags(kind: str = Query("", max_length=16), db: Session = Depends(get_db)):
    return {"items": catalog.tags_public(db, kind)}


@public.get("/topics/{slug}")
def topic(slug: str, db: Session = Depends(get_db)):
    t = catalog.get_tag(db, "skill", slug)
    return {**tag_out(t), "description": t.description}


@public.get("/covers/{name}")
def cover(name: str):
    try:
        data = job_covers.read_cover(name, prefix=COVER_PREFIX)
    except StorageError:
        raise HTTPException(502, "Kho lưu trữ tạm thời lỗi.") from None
    return Response(data, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'",
    })


@public.get("/people/{slug}")
def person(slug: str, db: Session = Depends(get_db)):
    p = catalog.get_person(db, slug)
    return {**person_out(p), "bio": p.bio, "linkedin": p.linkedin, "items": [card_out(r) for r in catalog.by_person(db, p.id)]}


def _viewer_state(v) -> dict:
    company = v.member.company if v.member else None
    return {
        "logged_in": v.user is not None, "is_member": v.member is not None,
        "membership_active": bool(company and membership_active(company)), "balance": company.points_balance if company else None,
    }


def _open(db: Session, slug: str, request: Request) -> tuple[Resource, Viewer]:
    """Tài liệu đang đăng; tài liệu đã gỡ / ẩn chỉ doanh nghiệp đã mở khoá còn mở được (đã trả điểm)."""
    r = db.scalar(select(Resource).where(Resource.slug == slug, *catalog.visible()))
    if r:
        return r, viewer(request, db, [r.id])
    r = db.scalar(select(Resource).where(Resource.slug == slug, Resource.access == "points"))
    v = viewer(request, db, [r.id]) if r else None
    if not r or r.id not in v.unlocked:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    return r, v


def _ask_quota(request: Request, v: Viewer):
    cfg = get_settings()
    return quota(request, v.user, "ask", cfg.resource_ask_per_user_day, cfg.resource_ask_per_ip_day)


def _opportunities(db: Session, r: Resource) -> dict | None:
    industries, rows = recommend.opportunities(db, r)
    return {"industries": industries, "items": [public_out(o) for o in rows]} if rows else None


@public.get("/{slug}")
def detail(slug: str, request: Request, db: Session = Depends(get_db)):
    """Không lưu cache dùng chung: nội dung phụ thuộc người xem (đã mở khoá thấy toàn bộ)."""
    r, v = _open(db, slug, request)
    full = v.can_read(r)
    first_person = r.people[0].person if r.people else None
    return {
        **card_out(r), "seo_title": r.seo_title, "summary": r.summary, "updated_at": iso(r.updated_at),
        **cut_content(r, full), "preview_lessons": r.preview_lessons, "locked": not full, "unlocked": r.id in v.unlocked,
        "assets": [files.asset_out(a, locked=not full) for a in r.assets if a.status == "ready"],
        "people_full": [{**person_out(link.person), "role": link.role, "bio": link.person.bio, "linkedin": link.person.linkedin} for link in r.people],
        "related": [card_out(x) for x in recommend.related(db, r, catalog.visible())],
        "opportunities": _opportunities(db, r),
        "more_from": {"person": person_out(first_person), "items": [card_out(x) for x in catalog.by_person(db, first_person.id, r.id, 4)]}
        if first_person else None,
        "viewer": _viewer_state(v),
        "ask": {"enabled": ai.configured(), "left": _ask_quota(request, v).left(db)},
    }


class AskIn(BaseModel):
    question: Line = Field(min_length=3, max_length=300)


@public.post("/{slug}/ask")
def ask_ai(slug: str, body: AskIn, request: Request, db: Session = Depends(get_db)):
    """Hỏi AI về tài liệu: chỉ trả lời từ phần người hỏi được xem; khách 3 câu / ngày / IP, đã đăng nhập 20 câu / ngày."""
    if not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")
    if not ai.configured():
        raise HTTPException(503, "Hỏi AI đang tạm tắt.")
    r, v = _open(db, slug, request)
    q = _ask_quota(request, v)
    left, hit = q.take(db, "Bạn đã dùng hết lượt hỏi AI hôm nay." + ("" if q.logged_in else " Đăng nhập để hỏi thêm."))
    try:
        out = ask.answer(db, r, body.question, v.can_read(r), v.user.id if v.user else None)
    except ai.AiError:
        q.give_back(db, hit)
        raise HTTPException(503, "AI đang bận, bạn thử lại sau ít phút nhé.") from None
    return {**out, "left": left}


class UnlockIn(BaseModel):
    points: int = Field(ge=0)  # giá đã hiện cho người dùng xác nhận


@public.post("/{slug}/unlock")
def unlock(slug: str, body: UnlockIn, m: MemberUser = Depends(current_member), db: Session = Depends(get_db)):
    r = catalog.get_visible(db, slug)
    u, charged = unlocks.unlock(db, m, r, body.points)
    db.refresh(m.company)
    return {"unlocked": True, "charged": charged, "points": u.points, "balance": m.company.points_balance}


@public.post("/{slug}/files/{asset_id}")
def download(slug: str, asset_id: int, request: Request, db: Session = Depends(get_db)):
    cfg = get_settings()
    if not origin_allowed(request, cfg):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")
    r, v = _open(db, slug, request)
    a = next((x for x in r.assets if x.id == asset_id and x.status == "ready"), None)
    if not a:
        raise HTTPException(404, "Không tìm thấy tệp.")
    if not v.user:
        raise HTTPException(401, "Đăng nhập để tải tài liệu.")
    if not v.can_read(r):
        raise HTTPException(402, "Mở khoá tài liệu để tải tệp.")
    return {"url": files.download_url(db, r, a, v.user, client_ip(request, cfg))}


# ================================================================== cổng thành viên


@member.get("/unlocked")
def my_unlocked(m: MemberUser = Depends(current_member), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResourceUnlock).where(ResourceUnlock.company_id == m.company_id, ResourceUnlock.refunded_at.is_(None))
                      .order_by(ResourceUnlock.created_at.desc())).all()
    # tài liệu bị gỡ sau khi mở vẫn hiện ở đây và vẫn mở được (đã trả điểm)
    return {"items": [{**unlocks.unlock_out(u), "url": catalog.url_of(u.resource)} for u in rows]}


# ================================================================== quản trị: tài liệu


def _get(db: Session, rid: int) -> Resource:
    r = db.get(Resource, rid)
    if not r:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    return r


def _check_publish(user: AdminUser, r: Resource | None, body: ResourceIn) -> None:
    """Đăng / gỡ / đổi lịch đăng của tài liệu đang đăng cần quyền resources.publish (lịch đăng quyết định lúc tài liệu lên trang)."""
    was = r is not None and r.status == "published"
    toggles = was != (body.status == "published")
    moved = r is not None and body.published_at is not None and (not r.published_at or abs(body.published_at - r.published_at) >= timedelta(minutes=1))
    reschedule = was and body.status == "published" and moved  # form gửi giờ tới phút: lệch giây không phải đổi lịch
    if (toggles or reschedule) and not permissions.has(user, "resources.publish"):
        raise HTTPException(403, "Bạn chưa có quyền đăng / gỡ / đổi lịch đăng tài liệu. Hãy lưu ở trạng thái Bản nháp.")


def admin_out(db: Session, r: Resource) -> dict:
    downloads = files.download_counts(db, r.id)
    return {
        **catalog.form_of(r), "id": r.id, "url": catalog.url_of(r), "created_at": iso(r.created_at), "updated_at": iso(r.updated_at),
        "is_live": r.status == "published" and bool(r.published_at) and r.published_at <= utcnow(),
        "slug_locked": bool(r.published_at), "article": {"id": r.article.id, "title": r.article.title} if r.article else None,
        "assets": [{**files.asset_out(a, locked=False), "status": a.status, "downloads": downloads.get(a.id, 0)} for a in r.assets],
        "unlocks": catalog.unlock_count(db, r.id),
    }


@admin.get("/meta")
def meta(_: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    tag_rows = db.scalars(select(ResourceTag).order_by(ResourceTag.kind, ResourceTag.sort_order, ResourceTag.name)).all()
    people = db.scalars(select(ResourcePerson).order_by(ResourcePerson.name)).all()
    return {
        "kinds": RESOURCE_KINDS, "statuses": RESOURCE_STATUSES, "access": RESOURCE_ACCESS, "bands": REVENUE_BANDS,
        "tag_kinds": TAG_KINDS, "person_roles": PERSON_ROLES, "default_price": get_settings().resource_default_price,
        "file_max_mb": get_settings().resource_file_max_mb,
        "tags": [{**tag_out(t), "is_active": t.is_active} for t in tag_rows], "people": [person_out(p) for p in people],
    }


@admin.post("/covers/init", status_code=201)
def cover_init(body: CoverInitIn, _: AdminUser = Depends(require_perm("resources.edit"))):
    return job_covers.init_upload(body.filename, body.size, prefix=COVER_PREFIX)


@admin.post("/covers/{upload_id}/complete")
def cover_complete(upload_id: str, _: AdminUser = Depends(require_perm("resources.edit"))):
    return job_covers.complete_upload(upload_id, prefix=COVER_PREFIX, public_path=COVER_PATH)


@admin.get("")
def admin_list(
    status: str = Query("", max_length=16), kind: str = Query("", max_length=16), q: str = Query("", max_length=100),
    _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db),
):
    stmt = select(Resource)
    if status:
        stmt = stmt.where(Resource.status == status)
    if kind:
        stmt = stmt.where(Resource.kind == kind)
    for w in fold(q).split()[:8]:
        stmt = stmt.where(or_(Resource.search_text.contains(w, autoescape=True), Resource.slug.contains(w.replace(" ", "-"), autoescape=True)))
    rows = db.scalars(stmt.order_by(Resource.updated_at.desc(), Resource.id.desc()).limit(300)).all()
    ids = [r.id for r in rows]
    unlocked = dict(db.execute(select(ResourceUnlock.resource_id, func.count()).where(ResourceUnlock.resource_id.in_(ids), ResourceUnlock.refunded_at.is_(None))
                               .group_by(ResourceUnlock.resource_id)).all())
    downloads = dict(db.execute(select(ResourceDownload.resource_id, func.count()).where(ResourceDownload.resource_id.in_(ids))
                                .group_by(ResourceDownload.resource_id)).all())
    counts = dict(db.execute(select(Resource.status, func.count()).group_by(Resource.status)).all())
    now = utcnow()
    return {
        "counts": counts,
        "items": [{
            "id": r.id, "slug": r.slug, "url": catalog.url_of(r), "title": r.title, "kind": r.kind, "status": r.status, "access": r.access,
            "price_points": r.price_points, "is_featured": r.is_featured, "cover_image": r.cover_image, "youtube_id": r.youtube_id, "article_id": r.article_id,
            "is_live": r.status == "published" and bool(r.published_at) and r.published_at <= now,
            "published_at": iso(r.published_at), "updated_at": iso(r.updated_at),
            "unlocks": unlocked.get(r.id, 0), "downloads": downloads.get(r.id, 0),
        } for r in rows],
    }


@admin.post("", status_code=201)
def admin_create(body: ResourceIn, background: BackgroundTasks, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    _check_publish(user, None, body)
    r = Resource(created_by_id=user.id)
    catalog.apply(db, r, body)
    db.add(r)
    chunks.refresh(db, r)
    db.commit()
    chunks.index_later(r.id, background)
    return admin_out(db, r)


class FromArticleIn(BaseModel):
    article_id: int


@admin.post("/from-article", status_code=201)
def admin_from_article(body: FromArticleIn, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    """Đưa bài Cẩm nang / Đào tạo có sẵn vào thư viện: thẻ trỏ sang bài, không chép nội dung. Tạo ở trạng thái nháp."""
    a = db.get(Article, body.article_id)
    if not a:
        raise HTTPException(404, "Không tìm thấy bài viết.")
    if db.scalar(select(Resource.id).where(Resource.article_id == a.id)):
        raise HTTPException(409, "Bài viết này đã có trong thư viện.")
    r = Resource(kind="guide", status="draft", title=a.title, subtitle=a.excerpt[:300], cover_image=a.cover_image, article_id=a.id,
                 slug=catalog.unique_slug(db, a.slug, a.title), created_by_id=user.id)
    r.search_text = chunks.padded(f"{a.title} {a.excerpt}")
    db.add(r)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Bài viết này đã có trong thư viện.") from None
    return admin_out(db, r)


@admin.get("/{rid}")
def admin_get(rid: int, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    return admin_out(db, _get(db, rid))


class ResourceSaveIn(ResourceIn):
    revision_note: Line = Field("", max_length=200)
    playbook_id: int | None = None  # lưu nội dung nạp từ bản AI soạn → đánh dấu bản đó "Đã dùng"


@admin.put("/{rid}")
def admin_update(
    rid: int, body: ResourceSaveIn, background: BackgroundTasks, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db),
):
    r = _get(db, rid)
    _check_publish(user, r, body)
    before = catalog.form_of(r)
    catalog.apply(db, r, body)
    chunks.refresh(db, r)  # cờ công khai của đoạn đổi cùng giao dịch: khoá tài liệu / giảm bài xem trước có hiệu lực ngay với Hỏi AI, tìm kiếm
    catalog.save_revision(db, r, before, user.id, body.revision_note)
    if body.playbook_id:
        resource_ai.mark_used(db, r, body.playbook_id, user)
    db.commit()
    chunks.index_later(r.id, background)
    return admin_out(db, r)


@admin.delete("/{rid}", status_code=204)
def admin_delete(rid: int, _: AdminUser = Depends(require_perm("resources.delete")), db: Session = Depends(get_db)):
    """Xoá vĩnh viễn (kèm tệp trên R2). Tài liệu đã có người mở khoá chỉ ẩn được (đổi trạng thái sang Đã ẩn)."""
    r = _get(db, rid)
    if catalog.unlock_count(db, r.id):
        raise HTTPException(409, "Đã có doanh nghiệp mở khoá tài liệu này — chỉ ẩn được, không xoá vĩnh viễn.")
    keys = files.delete_assets(db, list(r.assets))
    db.delete(r)
    db.commit()
    files.purge(keys)  # sau khi commit: xoá DB lỗi thì tệp còn nguyên
    return Response(status_code=204)


@admin.get("/{rid}/revisions")
def revisions(rid: int, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResourceRevision).where(ResourceRevision.resource_id == _get(db, rid).id)
                      .order_by(ResourceRevision.created_at.desc(), ResourceRevision.id.desc())).all()
    return {"items": [{"id": x.id, "note": x.note, "actor": x.actor.full_name if x.actor else "", "created_at": iso(x.created_at)} for x in rows]}


@admin.get("/{rid}/revisions/{rev_id}")
def revision(rid: int, rev_id: int, _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    """Dữ liệu form của bản cũ — trang soạn nạp vào form để xem / lưu lại (= khôi phục)."""
    x = db.get(ResourceRevision, rev_id)
    if not x or x.resource_id != rid:
        raise HTTPException(404, "Không tìm thấy bản cũ.")
    return x.content


class AssetInitIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=1)
    title: Line = Field("", max_length=200)


class AssetIn(BaseModel):
    title: Line = Field("", max_length=200)
    sort_order: int = Field(0, ge=0, le=9_999)


def _asset(db: Session, rid: int, aid: int) -> ResourceAsset:
    a = db.get(ResourceAsset, aid)
    if not a or a.resource_id != rid:
        raise HTTPException(404, "Không tìm thấy tệp.")
    return a


@admin.post("/{rid}/assets/init", status_code=201)
def asset_init(rid: int, body: AssetInitIn, user: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    a, url = files.init_upload(db, _get(db, rid), user, body.filename, body.size, body.title)
    return {"id": a.id, "upload_url": url, "content_type": a.content_type, "expires_in": 600}


@admin.post("/{rid}/assets/{aid}/complete")
def asset_complete(rid: int, aid: int, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    a = files.complete_upload(db, _asset(db, rid, aid))
    return {**files.asset_out(a, locked=False), "status": a.status, "downloads": 0}


@admin.put("/{rid}/assets/{aid}")
def asset_update(rid: int, aid: int, body: AssetIn, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    a = _asset(db, rid, aid)
    a.title, a.sort_order = body.title, body.sort_order
    db.commit()
    return {**files.asset_out(a, locked=False), "status": a.status}


@admin.delete("/{rid}/assets/{aid}", status_code=204)
def asset_delete(rid: int, aid: int, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    keys = files.delete_assets(db, [_asset(db, rid, aid)])
    db.commit()
    files.purge(keys)
    return Response(status_code=204)


# ================================================================== quản trị: thẻ


def _tag(db: Session, tid: int) -> ResourceTag:
    t = db.get(ResourceTag, tid)
    if not t:
        raise HTTPException(404, "Không tìm thấy thẻ.")
    return t


def _tag_admin_out(db: Session, t: ResourceTag, options: list[str] | None = None) -> dict:
    n = db.scalar(select(func.count()).select_from(resource_tag_links).where(resource_tag_links.c.tag_id == t.id)) or 0
    return {**tag_out(t), "description": t.description, "is_topic": t.is_topic, "sort_order": t.sort_order, "is_active": t.is_active,
            "opp_industry": t.opp_industry, "opp_industry_guess": recommend.opp_industries([t], options or recommend.industry_options(db)) if t.kind == "industry" else [],
            "count": n}


@tags_admin.get("")
def tag_list(_: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResourceTag).order_by(ResourceTag.kind, ResourceTag.sort_order, ResourceTag.name)).all()
    options = recommend.industry_options(db)
    return {"items": [_tag_admin_out(db, t, options) for t in rows], "opp_industries": options}


@tags_admin.post("", status_code=201)
def tag_create(body: TagIn, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    if body.kind not in TAG_KINDS:
        raise HTTPException(422, "Loại thẻ không hợp lệ.")
    slug = body.slug or slugify(body.name, max_len=80)
    if not slug:
        raise HTTPException(422, "Tên thẻ cần có chữ hoặc số.")
    if db.scalar(select(ResourceTag.id).where(ResourceTag.kind == body.kind, ResourceTag.slug == slug)):
        raise HTTPException(409, f"Đường dẫn “{slug}” đã được dùng, hãy đặt đường dẫn khác.")
    t = ResourceTag(kind=body.kind, slug=slug, name=body.name, description=body.description, is_topic=body.is_topic and body.kind == "skill",
                    opp_industry=body.opp_industry if body.kind == "industry" else "", sort_order=body.sort_order, is_active=body.is_active)
    db.add(t)
    db.commit()
    return _tag_admin_out(db, t)


@tags_admin.put("/{tid}")
def tag_update(tid: int, body: TagIn, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    """Loại thẻ và slug giữ nguyên sau khi tạo (trang chủ đề đã chia sẻ / lập chỉ mục)."""
    t = _tag(db, tid)
    if t.name != body.name:  # tên thẻ nằm trong chữ tìm kiếm của tài liệu
        chunks.mark_stale(db, select(resource_tag_links.c.resource_id).where(resource_tag_links.c.tag_id == tid))
    t.name, t.description, t.sort_order, t.is_active = body.name, body.description, body.sort_order, body.is_active
    t.is_topic = body.is_topic and t.kind == "skill"
    t.opp_industry = body.opp_industry if t.kind == "industry" else ""
    db.commit()
    return _tag_admin_out(db, t)


@tags_admin.delete("/{tid}", status_code=204)
def tag_delete(tid: int, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    db.delete(_tag(db, tid))  # gỡ khỏi mọi tài liệu (ON DELETE CASCADE ở bảng liên kết)
    db.commit()
    return Response(status_code=204)


# ================================================================== quản trị: diễn giả


def _person(db: Session, pid: int) -> ResourcePerson:
    p = db.get(ResourcePerson, pid)
    if not p:
        raise HTTPException(404, "Không tìm thấy diễn giả.")
    return p


def _person_admin_out(db: Session, p: ResourcePerson) -> dict:
    n = db.scalar(select(func.count()).select_from(ResourcePersonLink).where(ResourcePersonLink.person_id == p.id)) or 0
    return {**person_out(p), "bio": p.bio, "linkedin": p.linkedin, "count": n}


def _unique_person_slug(db: Session, wanted: str, name: str, exclude_id: int = 0) -> str:
    base = wanted or slugify(name, max_len=110) or "dien-gia"
    slug, n = base, 2
    while db.scalar(select(ResourcePerson.id).where(ResourcePerson.slug == slug, ResourcePerson.id != exclude_id)):
        slug, n = f"{base}-{n}", n + 1
    return slug


@people_admin.get("")
def person_list(_: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db)):
    return {"items": [_person_admin_out(db, p) for p in db.scalars(select(ResourcePerson).order_by(ResourcePerson.name))]}


@people_admin.post("", status_code=201)
def person_create(body: PersonIn, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    p = ResourcePerson(**body.model_dump(exclude={"slug"}), slug=_unique_person_slug(db, body.slug, body.name))
    db.add(p)
    db.commit()
    return _person_admin_out(db, p)


@people_admin.put("/{pid}")
def person_update(pid: int, body: PersonIn, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    p = _person(db, pid)
    if p.name != body.name:
        chunks.mark_stale(db, select(ResourcePersonLink.resource_id).where(ResourcePersonLink.person_id == pid))
    for f, v in body.model_dump(exclude={"slug"}).items():
        setattr(p, f, v)
    db.commit()
    return _person_admin_out(db, p)


@people_admin.delete("/{pid}", status_code=204)
def person_delete(pid: int, _: AdminUser = Depends(require_perm("resources.edit")), db: Session = Depends(get_db)):
    db.delete(_person(db, pid))
    db.commit()
    return Response(status_code=204)


# ================================================================== quản trị: mở khoá, hoàn điểm


def _unlock_admin_out(u: ResourceUnlock) -> dict:
    return {**unlocks.unlock_out(u), "company": {"id": u.company_id, "code": u.company.code, "name": u.company.name}}


@unlocks_admin.get("")
def unlock_list(
    resource_id: int | None = None, company_id: int | None = None,
    _: AdminUser = Depends(require_perm("resources.view")), db: Session = Depends(get_db),
):
    stmt = select(ResourceUnlock)
    if resource_id:
        stmt = stmt.where(ResourceUnlock.resource_id == resource_id)
    if company_id:
        stmt = stmt.where(ResourceUnlock.company_id == company_id)
    rows = db.scalars(stmt.order_by(ResourceUnlock.created_at.desc()).limit(500)).all()
    paid = db.scalar(select(func.coalesce(func.sum(ResourceUnlock.points), 0)).where(ResourceUnlock.refunded_at.is_(None))) or 0
    return {"items": [_unlock_admin_out(u) for u in rows], "total_points": int(paid)}


class RefundIn(BaseModel):
    note: Line = Field(min_length=3, max_length=300)


@unlocks_admin.post("/{uid}/refund")
def unlock_refund(uid: int, body: RefundIn, user: AdminUser = Depends(require_perm("resources.refund")), db: Session = Depends(get_db)):
    u = db.get(ResourceUnlock, uid)
    if not u:
        raise HTTPException(404, "Không tìm thấy lượt mở khoá.")
    return _unlock_admin_out(unlocks.refund(db, u, body.note, user))

