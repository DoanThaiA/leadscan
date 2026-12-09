"""Danh mục tài liệu: hiển thị công khai, tìm & lọc, chủ đề, liên quan, lưu / lịch sử bản (quản trị).

Tài liệu hiện công khai khi status = "published" và published_at ≤ hiện tại (ngày tương lai = hẹn giờ đăng).
Tài liệu trỏ sang bài viết (article_id) chỉ hiện khi bài đó cũng đang hiện.
Tìm kiếm (có dấu / không dấu, từ đồng nghĩa, xếp theo độ khớp, đoạn trích, theo nghĩa): resources/search.py.
"""

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, defer, lazyload

from app.db import utcnow
from app.models import DEFAULT_SECTION_SLUG, Article
from app.models_resources import (
    RESOURCE_ACCESS, RESOURCE_KINDS, REVENUE_BANDS, REVISIONS_KEEP, Resource, ResourcePerson, ResourcePersonLink,
    ResourceRevision, ResourceTag, ResourceUnlock, resource_tag_links,
)
from app.resources import chunks, search
from app.resources.content import ResourceIn
from app.routes.articles import _visible as article_visible
from app.schemas_jobs import slugify

SORTS = ("featured", "new")
TOPIC_ITEMS = 8


def iso(dt) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def visible() -> tuple:
    live_articles = select(Article.id).where(*article_visible())
    return (
        Resource.status == "published", Resource.published_at.is_not(None), Resource.published_at <= utcnow(),
        or_(Resource.article_id.is_(None), Resource.article_id.in_(live_articles)),
    )


def get_visible(db: Session, slug: str) -> Resource:
    r = db.scalar(select(Resource).where(Resource.slug == slug, *visible()))
    if not r:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    return r


def url_of(r: Resource) -> str:
    """Tài liệu trỏ sang bài viết → mở đúng trang bài viết cũ."""
    a = r.article
    if a:
        section = a.section.slug if a.section else DEFAULT_SECTION_SLUG
        return f"/cam-nang/{a.slug}" if section == DEFAULT_SECTION_SLUG else f"/bai-viet/{section}/{a.slug}"
    return f"/tai-nguyen/{r.slug}"


# ------------------------------------------------------------------ dữ liệu trả ra


def tag_out(t: ResourceTag) -> dict:
    return {"id": t.id, "kind": t.kind, "slug": t.slug, "name": t.name}


def person_out(p: ResourcePerson) -> dict:
    return {"id": p.id, "slug": p.slug, "name": p.name, "title": p.title, "company_name": p.company_name, "photo": p.photo}


def card_out(r: Resource) -> dict:
    return {
        "slug": r.slug, "url": url_of(r), "kind": r.kind, "kind_label": RESOURCE_KINDS.get(r.kind, r.kind),
        "title": r.title, "subtitle": r.subtitle, "cover_image": r.cover_image, "youtube_id": r.youtube_id,
        "duration_sec": r.duration_sec, "slide_count": r.slide_count,
        "company": {"name": r.company_name, "logo": r.company_logo, "band": r.revenue_band, "band_label": REVENUE_BANDS.get(r.revenue_band, "")},
        "tags": [tag_out(t) for t in r.tags if t.is_active],
        "people": [{**person_out(link.person), "role": link.role} for link in r.people],
        "access": r.access, "price_points": r.price_points, "is_featured": r.is_featured, "published_at": iso(r.published_at),
    }


# ------------------------------------------------------------------ danh sách, tìm, lọc


def _with_tag(kind: str, slug: str):
    return Resource.id.in_(
        select(resource_tag_links.c.resource_id).join(ResourceTag, ResourceTag.id == resource_tag_links.c.tag_id)
        .where(ResourceTag.kind == kind, ResourceTag.slug == slug)
    )


def _facets(db: Session, scope: list) -> dict:
    """Số tài liệu theo từng giá trị lọc, trong phạm vi đang tìm (chưa áp các bộ lọc khác) — bộ lọc không bao giờ ra 0 kết quả."""
    def count_by(col) -> dict:
        return dict(db.execute(select(col, func.count()).where(*scope).group_by(col)).all())

    ids = select(Resource.id).where(*scope)
    tag_rows = db.execute(
        select(ResourceTag.kind, ResourceTag.slug, ResourceTag.name, func.count())
        .join(resource_tag_links, resource_tag_links.c.tag_id == ResourceTag.id)
        .where(resource_tag_links.c.resource_id.in_(ids), ResourceTag.is_active.is_(True))
        .group_by(ResourceTag.id, ResourceTag.kind, ResourceTag.slug, ResourceTag.name, ResourceTag.sort_order)
        .order_by(ResourceTag.sort_order, ResourceTag.name)
    ).all()
    kinds, bands, access = count_by(Resource.kind), count_by(Resource.revenue_band), count_by(Resource.access)
    tags: dict[str, list] = {}
    for kind, slug, name, n in tag_rows:
        tags.setdefault(kind, []).append({"slug": slug, "name": name, "count": n})
    return {
        "kinds": [{"value": k, "label": v, "count": kinds[k]} for k, v in RESOURCE_KINDS.items() if kinds.get(k)],
        "bands": [{"value": k, "label": v, "count": bands[k]} for k, v in REVENUE_BANDS.items() if bands.get(k)],
        "access": [{"value": k, "label": v, "count": access[k]} for k, v in RESOURCE_ACCESS.items() if access.get(k)],
        "skills": tags.get("skill", []), "industries": tags.get("industry", []), "series": tags.get("series", []),
    }


INDEX_MAX = 5_000


def _cards():
    """select Resource để dựng thẻ / chấm điểm tìm kiếm: không nạp nội dung JSON và tệp (thẻ không dùng; vector vốn đã hoãn nạp)."""
    return select(Resource).options(defer(Resource.content), lazyload(Resource.assets))


def index_public(db: Session) -> list[dict]:
    """Mọi tài liệu đang đăng, mới nhất trước — cho mục lục và sitemap (1 lần gọi, không đếm bộ lọc / phân trang)."""
    return [card_out(r) for r in db.scalars(_cards().where(*visible()).order_by(Resource.published_at.desc(), Resource.id.desc()).limit(INDEX_MAX))]


def list_public(db: Session, *, q: str = "", skill: str = "", industry: str = "", series: str = "", kind: str = "", band: str = "",
                access: str = "", sort: str = "featured", page: int = 1, page_size: int = 24) -> dict:
    """mode: "browse" (không tìm), "keyword" (tìm theo từ, xếp theo độ khớp trừ khi chọn Mới nhất), "semantic" (theo từ ra 0 → gần nghĩa)."""
    groups = search.parse(q)
    filters = []
    for tag_kind, slug in (("skill", skill), ("industry", industry), ("series", series)):
        if slug:
            filters.append(_with_tag(tag_kind, slug))
    for col, value in ((Resource.kind, kind), (Resource.revenue_band, band), (Resource.access, access)):
        if value:
            filters.append(col == value)
    scope = [*visible(), *search.where(groups)]
    where = [*scope, *filters]
    start = (page - 1) * page_size
    out = {"page": page, "page_size": page_size, "mode": "keyword" if groups else "browse",
           "all_total": db.scalar(select(func.count()).select_from(Resource).where(*visible())) or 0}

    if groups:  # lọc lỏng bằng SQL → kiểm đúng dấu & chấm điểm trong Python (thư viện nhỏ), rồi cắt trang
        matched = search.rank(db, list(db.scalars(_cards().where(*scope))), groups)  # phạm vi tìm, chưa áp bộ lọc → đếm bộ lọc
        keep = set(db.scalars(select(Resource.id).where(*where))) if filters else None
        hits = [h for h in matched if keep is None or h.resource.id in keep]
        if sort == "new":
            hits = search.by_newest(hits)
        items = [{**card_out(h.resource), "match": search.snippet(h, groups)} for h in hits[start : start + page_size]]
        total = len(hits)
        scope = [*visible(), Resource.id.in_([h.resource.id for h in matched])]
    else:
        order = [Resource.is_featured.desc(), Resource.published_at.desc(), Resource.id.desc()] if sort != "new" else [Resource.published_at.desc(), Resource.id.desc()]
        total = db.scalar(select(func.count()).select_from(Resource).where(*where)) or 0
        items = [card_out(r) for r in db.scalars(_cards().where(*where).order_by(*order).offset(start).limit(page_size))]

    if groups and not total and page == 1:
        near = search.semantic(db, q, [*visible(), *filters])
        if near:
            out["mode"], total, items = "semantic", len(near), [card_out(r) for r in near]
            scope = [Resource.id.in_([r.id for r in near])]
    return {**out, "total": total, "items": items, "facets": _facets(db, scope)}


def topics(db: Session) -> list[dict]:
    """"Bài học theo chủ đề": thẻ kỹ năng được đánh dấu, mỗi thẻ tối đa TOPIC_ITEMS tài liệu."""
    out = []
    for t in db.scalars(select(ResourceTag).where(ResourceTag.kind == "skill", ResourceTag.is_topic.is_(True), ResourceTag.is_active.is_(True))
                        .order_by(ResourceTag.sort_order, ResourceTag.name)):
        rows = db.scalars(select(Resource).where(*visible(), _with_tag("skill", t.slug))
                          .order_by(Resource.is_featured.desc(), Resource.published_at.desc()).limit(TOPIC_ITEMS)).all()
        if rows:
            out.append({**tag_out(t), "description": t.description, "items": [{"title": r.title, "url": url_of(r), "kind": r.kind} for r in rows]})
    return out


def tags_public(db: Session, kind: str = "") -> list[dict]:
    ids = select(Resource.id).where(*visible())
    stmt = (
        select(ResourceTag, func.count(resource_tag_links.c.resource_id))
        .outerjoin(resource_tag_links, (resource_tag_links.c.tag_id == ResourceTag.id) & resource_tag_links.c.resource_id.in_(ids))
        .where(ResourceTag.is_active.is_(True)).group_by(ResourceTag.id).order_by(ResourceTag.kind, ResourceTag.sort_order, ResourceTag.name)
    )
    if kind:
        stmt = stmt.where(ResourceTag.kind == kind)
    return [{**tag_out(t), "description": t.description, "count": n} for t, n in db.execute(stmt).all()]


def get_tag(db: Session, kind: str, slug: str) -> ResourceTag:
    t = db.scalar(select(ResourceTag).where(ResourceTag.kind == kind, ResourceTag.slug == slug, ResourceTag.is_active.is_(True)))
    if not t:
        raise HTTPException(404, "Không tìm thấy chủ đề.")
    return t


def by_person(db: Session, person_id: int, exclude_id: int | None = None, limit: int = 50) -> list[Resource]:
    stmt = select(Resource).join(ResourcePersonLink).where(*visible(), ResourcePersonLink.person_id == person_id)
    if exclude_id:
        stmt = stmt.where(Resource.id != exclude_id)
    return list(db.scalars(stmt.order_by(Resource.published_at.desc()).limit(limit)))


def get_person(db: Session, slug: str) -> ResourcePerson:
    p = db.scalar(select(ResourcePerson).where(ResourcePerson.slug == slug))
    if not p:
        raise HTTPException(404, "Không tìm thấy diễn giả.")
    return p


# ------------------------------------------------------------------ quản trị: lưu, lịch sử bản


def form_of(r: Resource) -> dict:
    """Dữ liệu form (đúng dạng ResourceIn) — dùng cho trang soạn và để lưu bản cũ."""
    return {
        "title": r.title, "slug": r.slug, "kind": r.kind, "status": r.status, "seo_title": r.seo_title, "subtitle": r.subtitle,
        "summary": r.summary, "content": r.content or {}, "cover_image": r.cover_image, "youtube": r.youtube_id,
        "duration_sec": r.duration_sec, "slide_count": r.slide_count, "company_name": r.company_name, "company_mst": r.company_mst,
        "company_logo": r.company_logo, "revenue_band": r.revenue_band, "access": r.access, "price_points": r.price_points,
        "preview_lessons": r.preview_lessons, "is_featured": r.is_featured, "tag_ids": [t.id for t in r.tags],
        "people": [{"person_id": link.person_id, "role": link.role} for link in r.people], "published_at": iso(r.published_at),
    }


def unique_slug(db: Session, wanted: str, title: str, exclude_id: int | None = None) -> str:
    base = wanted or slugify(title, max_len=150) or "tai-lieu"
    slug, n = base, 2
    while db.scalar(select(Resource.id).where(Resource.slug == slug, Resource.id != (exclude_id or 0))):
        slug, n = f"{base}-{n}", n + 1
    return slug


def apply(db: Session, r: Resource, body: ResourceIn) -> None:
    """Ghi form vào tài liệu (chưa commit). Slug cố định sau lần đăng đầu tiên: link đã chia sẻ / Google đã lập chỉ mục."""
    tags = list(db.scalars(select(ResourceTag).where(ResourceTag.id.in_(body.tag_ids)))) if body.tag_ids else []
    if len(tags) != len(body.tag_ids):
        raise HTTPException(422, "Có thẻ không tồn tại.")
    people = {p.id: p for p in db.scalars(select(ResourcePerson).where(ResourcePerson.id.in_([x.person_id for x in body.people])))}
    if len(people) != len(body.people):
        raise HTTPException(422, "Có diễn giả không tồn tại.")
    if r.article_id and body.access != "free":
        raise HTTPException(422, "Tài liệu trỏ sang bài viết (bài viết vốn miễn phí) chỉ để Miễn phí.")

    if not r.published_at:
        r.slug = unique_slug(db, body.slug, body.title, exclude_id=r.id)
    for f in ("title", "kind", "status", "seo_title", "subtitle", "summary", "cover_image", "duration_sec", "slide_count", "company_name",
              "company_mst", "company_logo", "revenue_band", "access", "price_points", "preview_lessons", "is_featured"):
        setattr(r, f, getattr(body, f))
    r.youtube_id = body.youtube
    r.content = body.content.model_dump()
    r.tags = sorted(tags, key=lambda t: body.tag_ids.index(t.id))
    old = {link.person_id: link for link in r.people}
    r.people = [old.get(x.person_id) or ResourcePersonLink(person_id=x.person_id) for x in body.people]
    for i, (link, ref) in enumerate(zip(r.people, body.people)):
        link.role, link.sort_order, link.person = ref.role, i, people[ref.person_id]
    if body.published_at:
        r.published_at = body.published_at
    if r.status == "published" and not r.published_at:
        r.published_at = utcnow()
    r.search_text = chunks.search_text(r)


def save_revision(db: Session, r: Resource, before: dict, actor_id: int | None, note: str = "") -> None:
    if before == form_of(r):
        return
    db.add(ResourceRevision(resource_id=r.id, content=before, note=note[:200], actor_id=actor_id))
    db.flush()
    stale = db.scalars(select(ResourceRevision.id).where(ResourceRevision.resource_id == r.id)
                       .order_by(ResourceRevision.created_at.desc(), ResourceRevision.id.desc()).offset(REVISIONS_KEEP)).all()
    for rid in stale:
        db.delete(db.get(ResourceRevision, rid))


def unlock_count(db: Session, resource_id: int) -> int:
    return db.scalar(select(func.count()).select_from(ResourceUnlock).where(ResourceUnlock.resource_id == resource_id)) or 0
