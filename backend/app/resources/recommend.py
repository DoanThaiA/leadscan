"""Gợi ý trên trang chi tiết tài liệu.

  related()        "Học tiếp kỹ năng này": chung thẻ kỹ năng (nặng nhất), chung ngành / chuỗi, gần nghĩa (vector), cùng định dạng;
                   thiếu thì bù tài liệu mới cùng định dạng.
  opportunities()  "Cơ hội cùng ngành": cơ hội công khai đang bán (/co-hoi) thuộc ngành của tài liệu — ngành lấy từ thẻ ngành
                   (thẻ có chọn "ngành cơ hội" thì dùng, chưa chọn thì đoán theo tên thẻ).
"Thêm từ diễn giả" dùng catalog.by_person.
"""

from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Opportunity
from app.models_resources import Resource, ResourceTag, resource_tag_links
from app.registration_form import INDUSTRIES
from app.resources import search
from app.resources.content import fold
from app.services import embedding as emb

RELATED_ITEMS = 6
NEAREST_CANDIDATES = 20
OPP_ITEMS = 3
W_SKILL, W_OTHER_TAG, W_MEANING, W_KIND = 3.0, 1.5, 6.0, 0.5


def related(db: Session, r: Resource, visible: list) -> list[Resource]:
    tag_ids = [t.id for t in r.tags]
    skill_ids = {t.id for t in r.tags if t.kind == "skill"}
    scope = [*visible, Resource.id != r.id]
    candidates: set[int] = set()
    if tag_ids:
        candidates |= set(db.scalars(select(resource_tag_links.c.resource_id).join(Resource, Resource.id == resource_tag_links.c.resource_id)
                                     .where(*scope, resource_tag_links.c.tag_id.in_(tag_ids))))
    me = db.scalar(select(Resource.embedding).where(Resource.id == r.id))
    meaning: dict[int, float] = {}
    if me and r.embedding_model:
        meaning = {rid: cos for cos, rid in search.nearest(db, me, r.embedding_model, scope, NEAREST_CANDIDATES)}
        candidates |= set(meaning)

    def score(x: Resource) -> float:
        shared = [t for t in x.tags if t.id in tag_ids]
        return (W_SKILL * sum(t.id in skill_ids for t in shared) + W_OTHER_TAG * sum(t.id not in skill_ids for t in shared)
                + W_MEANING * max(meaning.get(x.id, 0.0), 0.0) + W_KIND * (x.kind == r.kind))

    rows = db.scalars(select(Resource).where(Resource.id.in_(candidates))).all() if candidates else []
    picked = sorted(rows, key=lambda x: (-score(x), -(x.published_at.timestamp() if x.published_at else 0)))[:RELATED_ITEMS]
    if len(picked) < RELATED_ITEMS:
        picked += db.scalars(select(Resource).where(*scope, Resource.kind == r.kind, Resource.id.not_in([x.id for x in picked]))
                             .order_by(Resource.published_at.desc()).limit(RELATED_ITEMS - len(picked))).all()
    return picked


def industry_options(db: Session) -> list[str]:
    """Ngành cơ hội chọn được cho thẻ ngành: danh mục ngành đăng ký + các ngành cơ hội đang dùng thực tế."""
    used = db.scalars(select(Opportunity.industry).where(Opportunity.industry != "").distinct())
    return [*INDUSTRIES, *sorted(set(used) - set(INDUSTRIES))]


def opp_industries(tags: list[ResourceTag], options: list[str] = INDUSTRIES) -> list[str]:
    """Ngành cơ hội của các thẻ ngành: thẻ đã chọn thì dùng; chưa thì đoán ("Cơ khí" → "Cơ khí & máy móc", "carton" → "Bao bì & in ấn")."""
    out: list[str] = []
    for t in tags:
        if t.kind != "industry":
            continue
        if t.opp_industry:
            out.append(t.opp_industry)
            continue
        name, concepts = fold(t.name), emb.concepts(t.name)
        direct = [i for i in options if name in fold(i) or fold(i) in name]  # tên khớp thẳng trước, khái niệm chỉ để bù
        out += direct or [i for i in options if concepts & emb.concepts(i)]
    return list(dict.fromkeys(out))


def opportunities(db: Session, r: Resource) -> tuple[list[str], list[Opportunity]]:
    industries = opp_industries(r.tags, industry_options(db))
    if not industries:
        return [], []
    rows = db.scalars(
        select(Opportunity).options(selectinload(Opportunity.contacts))
        .where(Opportunity.status == "published", Opportunity.industry.in_(industries), Opportunity.sold_count < Opportunity.max_buyers,
               or_(Opportunity.deadline.is_(None), Opportunity.deadline >= date.today()))
        .order_by(Opportunity.published_at.desc().nullslast(), Opportunity.id.desc()).limit(OPP_ITEMS)
    ).unique().all()
    return industries, list(rows)
