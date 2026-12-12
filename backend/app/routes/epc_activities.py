"""Chương trình đào tạo, báo cáo, nhóm ngành và kết nối quốc tế."""

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import chapter_options, current_account, member_chapters, require_chapter
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import EpcApplication, EpcChapter
from app.models_epc_activities import EpcActivity, EpcActivityMember, EpcGroupMessage, EpcInternationalPartner
from app.models_epc_members import EpcAccount
from app.routes.epc import VN, _iso, _lock_keys
from app.routes.epc_meetings import _account_in_chapter
from app.schemas import Line
from app.services.events import now_vn

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")
public = APIRouter(prefix="/api/epc")
ActivityKind = Literal["course", "orientation", "report", "group", "international", "tour"]


class ActivityIn(BaseModel):
    chapter_id: int = Field(gt=0)
    kind: ActivityKind
    title: Line = Field(min_length=3, max_length=200)
    summary: str = Field(min_length=3, max_length=3000)
    content: str = Field(min_length=3, max_length=16000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: Line = Field("", max_length=200)
    language: Literal["vi", "vi-en", "vi-zh"] = "vi"
    partner_id: int | None = Field(None, gt=0)


class TextIn(BaseModel):
    message: str = Field(min_length=2, max_length=3500)


class PartnerIn(BaseModel):
    chapter_id: int = Field(gt=0)
    company: Line = Field(min_length=3, max_length=200)
    country: Line = Field(min_length=2, max_length=100)
    registration: Line = Field(min_length=2, max_length=250)
    representative: Line = Field(min_length=2, max_length=180)
    references: str = Field(min_length=3, max_length=6000)
    screening: str = Field(min_length=3, max_length=6000)


class ReviewIn(BaseModel):
    status: Literal["approved", "rejected"]


def _date(d: datetime | None):
    return d.replace(tzinfo=VN).isoformat() if d else None


def _activity(d: EpcActivity, *, internal: bool = False) -> dict:
    return {"id": d.id, "kind": d.kind, "title": d.title, "summary": d.summary, "language": d.language,
            "starts_at": _date(d.starts_at), "ends_at": _date(d.ends_at), "venue": d.venue,
            **({"chapter_id": d.chapter_id, "content": d.content, "partner_id": d.partner_id, "published": bool(d.published_at)}
               if internal else {})}


def _partner(p: EpcInternationalPartner) -> dict:
    return {"id": p.id, "chapter_id": p.chapter_id, "company": p.company, "country": p.country, "status": p.status,
            "registration": p.registration, "representative": p.representative, "references": p.references,
            "screening": p.screening, "reviewed_at": _iso(p.reviewed_at)}


def _get(db: Session, activity_id: int, lock: bool = False) -> EpcActivity:
    stmt = select(EpcActivity).where(EpcActivity.id == activity_id)
    d = db.scalar(stmt.with_for_update(of=EpcActivity) if lock else stmt)
    if not d:
        raise HTTPException(404, "Không tìm thấy hoạt động.")
    return d


def _can_open(db: Session, a: EpcAccount, d: EpcActivity) -> None:
    if not d.published_at or not _account_in_chapter(db, a, d.chapter_id):
        raise HTTPException(404, "Hoạt động chưa được công bố trong Chi hội của bạn.")


def _publishable(stmt):
    return stmt.where(EpcActivity.published_at.is_not(None))


@public.get("/activities")
def activities_public(kind: ActivityKind, db: Session = Depends(get_db)):
    if kind == "group":
        return {"items": []}
    stmt = select(EpcActivity).join(EpcChapter, EpcChapter.id == EpcActivity.chapter_id).where(
        EpcActivity.kind == kind, EpcChapter.is_public.is_(True),
    )
    if kind != "report":
        stmt = stmt.where(EpcActivity.ends_at >= now_vn())
    return {"items": [_activity(d) for d in db.scalars(_publishable(stmt).order_by(EpcActivity.id.desc()).limit(60))]}


@member.get("/activities")
def my_activities(kind: ActivityKind, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.execute(_publishable(select(EpcActivity, EpcActivityMember).outerjoin(EpcActivityMember,
        (EpcActivityMember.activity_id == EpcActivity.id) & (EpcActivityMember.account_id == a.id))).where(
        EpcActivity.chapter_id.in_(member_chapters(a.member_id)), EpcActivity.kind == kind,
    ).order_by(EpcActivity.id.desc()).limit(100))
    return {"items": [_activity(d, internal=True) | {"enrolled": r is not None, "completed_at": _iso(r.completed_at) if r else None}
                      for d, r in rows]}


@member.post("/activities/{activity_id}/enrol", status_code=204)
def enrol(activity_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    d = _get(db, activity_id, lock=True)
    _can_open(db, a, d)
    if d.kind == "report" or (d.ends_at and d.ends_at < now_vn()):
        raise HTTPException(409, "Hoạt động đã đóng đăng ký.")
    if not db.get(EpcActivityMember, (d.id, a.id)):
        db.add(EpcActivityMember(activity_id=d.id, account_id=a.id))
        db.commit()


def _group(db: Session, activity_id: int, a: EpcAccount) -> EpcActivity:
    d = _get(db, activity_id)
    _can_open(db, a, d)
    if d.kind != "group" or not db.get(EpcActivityMember, (d.id, a.id)):
        raise HTTPException(403, "Cần tham gia nhóm để xem trao đổi.")
    return d


@member.get("/activities/{activity_id}/messages")
def messages(activity_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    d = _group(db, activity_id, a)
    rows = db.execute(select(EpcGroupMessage, ClubMember.company).join(EpcAccount, EpcAccount.id == EpcGroupMessage.account_id)
                      .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(EpcGroupMessage.activity_id == d.id)
                      .order_by(EpcGroupMessage.id.desc()).limit(100))
    return {"items": [{"id": r.id, "message": r.message, "company": company, "created_at": _iso(r.created_at)} for r, company in rows]}


@member.post("/activities/{activity_id}/messages", status_code=201)
def post_message(activity_id: int, body: TextIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    d = _group(db, activity_id, a)
    if len(body.message.strip()) < 2:
        raise HTTPException(422, "Nhập nội dung trao đổi.")
    row = EpcGroupMessage(activity_id=d.id, account_id=a.id, message=body.message.strip())
    db.add(row)
    db.commit()
    return {"id": row.id}


@admin.get("/activities")
def manage(user: AdminUser = Depends(require_perm("epc_activities.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    ids = [c["id"] for c in chapters]
    activities = db.scalars(select(EpcActivity).where(EpcActivity.chapter_id.in_(ids)).order_by(EpcActivity.id.desc()).limit(150))
    partners = db.scalars(select(EpcInternationalPartner).where(EpcInternationalPartner.chapter_id.in_(ids))
                          .order_by(EpcInternationalPartner.id.desc()).limit(150))
    return {"chapters": chapters, "items": [_activity(d, internal=True) for d in activities], "partners": [_partner(p) for p in partners]}


@admin.post("/activities", status_code=201)
def create_activity(body: ActivityIn, user: AdminUser = Depends(require_perm("epc_activities.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    if not db.get(EpcChapter, body.chapter_id):
        raise HTTPException(422, "Chọn Chi hội hợp lệ.")
    if not all(value.strip() for value in (body.title, body.summary, body.content)):
        raise HTTPException(422, "Nhập tiêu đề, tóm tắt và nội dung.")
    def local(value):
        return value.astimezone(VN).replace(tzinfo=None) if value and value.tzinfo else value

    starts, ends = local(body.starts_at), local(body.ends_at)
    if body.kind not in ("report", "group") and (not starts or not ends or ends <= starts or ends <= now_vn()):
        raise HTTPException(422, "Chọn mốc bắt đầu và kết thúc hợp lệ cho hoạt động.")
    if bool(starts) != bool(ends) or (starts and ends and starts >= ends):
        raise HTTPException(422, "Kiểm tra lại ngày giờ.")
    if body.kind == "orientation" and ends - starts != timedelta(hours=4):
        raise HTTPException(422, "Khóa định hướng có thời lượng 4 giờ.")
    if body.kind == "international" and (body.language == "vi" or not body.partner_id or ends - starts != timedelta(hours=3)):
        raise HTTPException(422, "Phiên quốc tế cần đối tác đã thẩm định, song ngữ và lịch 180 phút.")
    if body.partner_id:
        partner = db.get(EpcInternationalPartner, body.partner_id)
        if not partner or partner.chapter_id != body.chapter_id or partner.status != "approved":
            raise HTTPException(422, "Chọn đối tác đã thẩm định của cùng Chi hội.")
    d = EpcActivity(**body.model_dump(exclude={"starts_at", "ends_at"}), starts_at=starts, ends_at=ends)
    db.add(d)
    db.commit()
    return _activity(d, internal=True)


@admin.post("/activities/{activity_id}/publish", status_code=204)
def publish(activity_id: int, user: AdminUser = Depends(require_perm("epc_activities.edit")), db: Session = Depends(get_db)):
    d = _get(db, activity_id, lock=True)
    require_chapter(db, user, d.chapter_id)
    if d.partner_id:
        _lock_keys(db, f"international-partner:{d.partner_id}")
        if db.get(EpcInternationalPartner, d.partner_id).status != "approved":
            raise HTTPException(409, "Đối tác chưa được thẩm định.")
    if d.ends_at and d.ends_at <= now_vn():
        raise HTTPException(409, "Hoạt động đã qua thời gian tổ chức.")
    if not d.published_at:
        d.published_at = utcnow()
        db.commit()


@admin.post("/activities/{activity_id}/unpublish", status_code=204)
def unpublish(activity_id: int, user: AdminUser = Depends(require_perm("epc_activities.edit")), db: Session = Depends(get_db)):
    d = _get(db, activity_id, lock=True)
    require_chapter(db, user, d.chapter_id)
    if d.partner_id:
        _lock_keys(db, f"international-partner:{d.partner_id}")
    d.published_at = None
    db.commit()


@admin.get("/activities/{activity_id}/roster")
def roster(activity_id: int, user: AdminUser = Depends(require_perm("epc_activities.view")), db: Session = Depends(get_db)):
    d = _get(db, activity_id)
    require_chapter(db, user, d.chapter_id)
    rows = db.execute(select(EpcActivityMember, ClubMember.company).join(EpcAccount, EpcAccount.id == EpcActivityMember.account_id)
                      .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(EpcActivityMember.activity_id == d.id))
    return {"items": [{"account_id": r.account_id, "company": name, "completed_at": _iso(r.completed_at)}
                      for r, name in rows]}


@admin.post("/activities/{activity_id}/complete/{account_id}", status_code=204)
def complete(activity_id: int, account_id: int, user: AdminUser = Depends(require_perm("epc_activities.edit")), db: Session = Depends(get_db)):
    d = _get(db, activity_id, lock=True)
    require_chapter(db, user, d.chapter_id)
    if not d.published_at or (d.starts_at and d.starts_at > now_vn()):
        raise HTTPException(409, "Hoạt động chưa diễn ra.")
    r = db.get(EpcActivityMember, (d.id, account_id))
    if not r:
        raise HTTPException(404, "Hội viên chưa đăng ký.")
    if not r.completed_at:
        r.completed_at = utcnow()
        db.commit()


@admin.post("/international-partners", status_code=201)
def create_partner(body: PartnerIn, user: AdminUser = Depends(require_perm("epc_activities.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    if not db.get(EpcChapter, body.chapter_id) or not all(v.strip() for v in
        (body.company, body.country, body.registration, body.representative, body.references, body.screening)):
        raise HTTPException(422, "Cần nhập đầy đủ hồ sơ thẩm định của đối tác.")
    p = EpcInternationalPartner(**body.model_dump())
    db.add(p)
    db.commit()
    return _partner(p)


@admin.patch("/international-partners/{partner_id}")
def review_partner(partner_id: int, body: ReviewIn, user: AdminUser = Depends(require_perm("epc_activities.edit")),
                   db: Session = Depends(get_db)):
    _lock_keys(db, f"international-partner:{partner_id}")
    p = db.get(EpcInternationalPartner, partner_id)
    if not p:
        raise HTTPException(404, "Không tìm thấy đối tác.")
    require_chapter(db, user, p.chapter_id)
    if body.status == "rejected" and db.scalar(select(EpcActivity.id).where(
        EpcActivity.partner_id == p.id, EpcActivity.published_at.is_not(None), EpcActivity.ends_at >= now_vn(),
    ).limit(1)):
        raise HTTPException(409, "Đối tác đang có phiên đã công bố. Xử lý phiên trước khi đổi trạng thái.")
    if body.status == "rejected" and db.scalar(select(EpcApplication.id).where(
        EpcApplication.international_partner_id == p.id, EpcApplication.status == "approved",
    ).limit(1)):
        raise HTTPException(409, "Hồ sơ đã dùng để kết nạp hội viên. Ban điều hành cần xử lý tư cách hội viên trước.")
    p.status, p.reviewed_by_id, p.reviewed_at = body.status, user.id, utcnow()
    db.commit()
    return _partner(p)
